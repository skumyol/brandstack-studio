import { test, expect, Page } from '@playwright/test';

const labels = ['Project intake', 'Context analysis', 'Audience', 'Brand opportunity', 'Positioning', 'Brand story', 'Brand pillars', 'Naming', 'Experience blueprint', 'Design and sensory cues', 'Visual identity brief', 'Deck outline', 'Critique', 'Client review', 'Client email', 'Final handover'];

async function mockWorkspace(page: Page) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'ana@example.test' };
    if (path === '/projects/401') body = { id: 401, name: 'Morrow House', project_type: 'hotel', can_edit: true };
    if (path === '/projects/401/workflow') body = labels.map((label, index) => ({ id: index + 1, step_key: index ? `step_${index}` : 'intake', label, status: index ? 'blocked' : 'active', order_index: index }));
    if (path === '/projects/401/brief') body = { content_markdown: '', content_json: '{}' };
    if (path === '/projects/401/brief-fields') body = { fields: [] };
    if (path === '/projects/401/chat/threads') body = [{ id: 1, title: 'Strategy', message_count: 0 }];
    if (path === '/projects/401/next-step') body = { step_key: 'intake', label: 'Project intake', suggestions: ['Help me define the brief.', 'What should we learn about this brand?'] };
    if (path === '/provider-keys') body = [{ id: 1, provider: 'openai' }];
    if (path === '/hermes/status') body = { enabled: false };
    if (path === '/projects/401/workflow/available') body = { available: [] };
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: ': connected\n\n' });
    await route.fulfill({ json: body });
  });
}

for (const viewport of [{ width: 375, height: 812 }, { width: 768, height: 1024 }, { width: 1366, height: 768 }, { width: 1440, height: 900 }]) {
  test(`workspace stays focused and usable at ${viewport.width}x${viewport.height}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await mockWorkspace(page);
    await page.goto('/projects/401');
    const composer = page.getByRole('textbox', { name: 'Brainstorm message' });
    await expect(composer).toBeVisible();
    await expect(page.getByLabel('AI connection')).toBeHidden();
    await page.screenshot({ path: `/tmp/brandstack-workspace-${viewport.width}.png` });
    const conversation = page.getByRole('log', { name: 'Brainstorm conversation' });
    expect((await conversation.boundingBox())!.y).toBeLessThanOrEqual(164);
    expect((await page.locator('form.prompt-input:visible').boundingBox())!.height).toBeLessThanOrEqual(110);
    await expect(page.getByRole('button', { name: 'Send', exact: true })).toBeInViewport({ ratio: 1 });
    if (viewport.width >= 1024) {
      const sidebar = page.getByRole('complementary', { name: 'Project workflow' });
      for (const label of labels) await expect(sidebar.getByRole('button', { name: new RegExp(label, 'i') }).first()).toBeInViewport({ ratio: 1 });
      await expect(sidebar.getByRole('button', { name: 'Complete step', exact: true })).toBeInViewport();
    }
    await composer.fill('Preserve this brand direction.');
    await page.getByRole('button', { name: 'Chat', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Chat', exact: true })).toBeFocused();
    await expect(page.getByRole('button', { name: 'Chat history', exact: true })).toBeVisible();
    await page.screenshot({ path: `/tmp/brandstack-step-chat-${viewport.width}.png` });
    await page.getByRole('button', { name: 'Conversation actions', exact: true }).click();
    await expect(page.getByRole('menuitem', { name: 'New chat', exact: true })).toBeVisible();
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Brainstorm', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Brainstorm', exact: true })).toBeFocused();
    await expect(composer).toHaveValue('Preserve this brand direction.');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight)).toBe(true);
  });
}

test('workflow management is a compact dialog and returns focus to its trigger', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockWorkspace(page);
  await page.goto('/projects/401');
  const trigger = page.getByRole('button', { name: 'Edit workflow', exact: true });
  await trigger.click();
  const editor = page.getByRole('dialog', { name: 'Edit workflow', exact: true });
  await expect(editor).toBeVisible();
  expect((await editor.locator('[data-step-key]').first().boundingBox())!.height).toBeLessThanOrEqual(60);
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await expect(page.getByRole('textbox', { name: 'Brainstorm message' })).toBeVisible();
});

test('mobile conversation tools stay on one composer row after a response', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await mockWorkspace(page);
  await page.route('**/api/projects/401/chat/brainstorm/stream', route => route.fulfill({ contentType: 'text/event-stream', body: 'event: chunk\ndata: {"text":"A direction to keep."}\n\nevent: done\ndata: {"full_response":"A direction to keep."}\n\n' }));
  await page.goto('/projects/401');
  await page.getByRole('textbox', { name: 'Brainstorm message' }).fill('Explore this direction.');
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Save as context', exact: true })).toBeVisible();
  await page.screenshot({ path: '/tmp/brandstack-workspace-conversation-375.png' });
  expect((await page.locator('form.prompt-input:visible').boundingBox())!.height).toBeLessThanOrEqual(112);
  await expect(page.getByRole('button', { name: 'Send', exact: true })).toBeInViewport({ ratio: 1 });
});

test('closing a mobile workflow editor returns to the workflow before the workspace', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await mockWorkspace(page);
  await page.goto('/projects/401');
  const trigger = page.getByRole('button', { name: 'Workflow', exact: true });
  await trigger.click();
  await page.getByRole('button', { name: 'Edit workflow', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Edit workflow', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Edit workflow', exact: true })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
});
