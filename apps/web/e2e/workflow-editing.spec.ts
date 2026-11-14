import { test, expect, Page } from '@playwright/test';

type Step = { id: number; step_key: string; label: string; status: string; order_index: number };
async function mockWorkflow(page: Page, options: { failAdd?: boolean; failReorder?: boolean; failAvailable?: boolean } = {}) {
  const state = {
    steps: [
      { id: 1, step_key: 'intake', label: 'Project Intake', status: 'active', order_index: 0 },
      { id: 2, step_key: 'positioning', label: 'Positioning', status: 'blocked', order_index: 1 },
      { id: 3, step_key: 'naming', label: 'Naming', status: 'blocked', order_index: 2 },
    ] as Step[],
  };
  await page.route('**/api/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@example.test' };
    if (path === '/projects/401') body = { id: 401, name: 'Morrow House', project_type: 'hotel', can_edit: true };
    if (path === '/projects/401/brief') body = { content_markdown: '', content_json: '{}' };
    if (path === '/projects/401/brief-fields') body = { fields: [] };
    if (path === '/projects/401/workflow/available') {
      if (options.failAvailable) return route.fulfill({ status: 503, json: { detail: 'Templates unavailable' } });
      body = { available: [{ step_key: 'audit', label: 'Brand audit' }] };
    }
    if (path === '/projects/401/workflow') {
      if (request.method() === 'POST') {
        if (options.failAdd) return route.fulfill({ status: 503, json: { detail: 'Could not save this step.' } });
        state.steps.push({ id: 4, ...request.postDataJSON(), status: 'blocked', order_index: state.steps.length });
      }
      body = state.steps;
    }
    if (path === '/projects/401/workflow/reorder') {
      if (options.failReorder) return route.fulfill({ status: 503, json: { detail: 'Could not save this order.' } });
      state.steps = request.postDataJSON().step_keys.map((key: string, order_index: number) => ({ ...state.steps.find(s => s.step_key === key)!, order_index }));
      body = state.steps;
    }
    if (path === '/projects/401/next-step') body = { step_key: 'intake', suggestions: [], tips: [] };
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: ': connected\n\n' });
    return route.fulfill({ json: body });
  });
  return state;
}

for (const width of [375, 768, 1440]) {
  test(`create and reorder a custom workflow step at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    const state = await mockWorkflow(page);
    await page.goto('/projects/401');
    if (width < 1024) await page.getByRole('button', { name: 'Workflow', exact: true }).click();
    const sidebar = page.getByRole('complementary', { name: 'Project workflow' });
    await sidebar.getByRole('button', { name: 'Edit workflow' }).click();
    const editor = page.getByRole('dialog', { name: 'Edit workflow', exact: true });
    await expect(editor.getByRole('button', { name: 'Move Project Intake up' })).toBeDisabled();
    await editor.getByRole('button', { name: 'Add step', exact: true }).click();
    await editor.getByRole('textbox', { name: 'Step name' }).fill('Stakeholder workshop');
    await editor.getByRole('button', { name: 'Create step', exact: true }).click();
    await expect.poll(() => state.steps.length).toBe(4);
    await editor.getByRole('button', { name: 'Move Stakeholder workshop up' }).click();
    await expect.poll(() => state.steps.map(s => s.label)).toEqual(['Project Intake', 'Positioning', 'Stakeholder workshop', 'Naming']);
    const keys = await editor.locator('[data-step-key]').evaluateAll(rows => rows.map(row => row.getAttribute('data-step-key')));
    expect(keys).toEqual(state.steps.map(s => s.step_key));
    await page.screenshot({ path: testInfo.outputPath(`workflow-${width}.png`) });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.reload();
    if (width < 1024) await page.getByRole('button', { name: 'Workflow', exact: true }).click();
    await expect(sidebar.locator('[data-step-key]').nth(2)).toContainText('Stakeholder workshop');
  });
}

test('failed step creation preserves the name and can be retried without template access', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const options = { failAdd: true, failAvailable: true };
  const state = await mockWorkflow(page, options);
  await page.goto('/projects/401');
  const sidebar = page.getByRole('complementary', { name: 'Project workflow' });
  await sidebar.getByRole('button', { name: 'Add step', exact: true }).click();
  const editor = page.getByRole('dialog', { name: 'Edit workflow', exact: true });
  const name = editor.getByRole('textbox', { name: 'Step name' });
  await name.fill('Client workshop');
  await editor.getByRole('button', { name: 'Create step', exact: true }).click();
  await expect(editor.getByRole('alert').filter({ hasText: 'Could not save this step.' })).toBeVisible();
  await expect(name).toHaveValue('Client workshop');
  options.failAdd = false;
  await editor.getByRole('button', { name: 'Create step', exact: true }).click();
  await expect.poll(() => state.steps.length).toBe(4);
});

test('failed ordering restores the saved order and supports retry', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const options = { failReorder: true };
  const state = await mockWorkflow(page, options);
  await page.goto('/projects/401');
  const sidebar = page.getByRole('complementary', { name: 'Project workflow' });
  await sidebar.getByRole('button', { name: 'Edit workflow' }).click();
  const editor = page.getByRole('dialog', { name: 'Edit workflow', exact: true });
  await editor.getByRole('button', { name: 'Move Naming up' }).click();
  await expect(editor.getByRole('alert')).toContainText('Could not save this order.');
  await expect(editor.locator('[data-step-key]').nth(2)).toContainText('Naming');
  options.failReorder = false;
  await editor.getByRole('button', { name: 'Move Naming up' }).click();
  await expect.poll(() => state.steps[1].step_key).toBe('naming');
});
