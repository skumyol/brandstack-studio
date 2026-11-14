import { test, expect, Page } from '@playwright/test';

const project = { id: 401, name: 'QA Hotel', project_type: 'hotel', market: 'Singapore', client_name: 'QA', stage: 'strategy', status: 'active' };

function sse(events: [string, Record<string, unknown>][]): string {
  return events.map(([ev, data]) => `event: ${ev}\ndata: ${JSON.stringify(data)}\n\n`).join('');
}

const FULL_STREAM = sse([
  ['metadata', { provider: 'openai', model: 'gpt-5', agent: 'brand_strategist', workflow_step: 'intake' }],
  ['chunk', { text: 'The positioning draft.' }],
  ['validation', { valid: false, errors: [], warnings: ['Consider the luxury segment more carefully'], missing_sections: ['audience'] }],
  ['critique', { scores: { clarity: 'Strong', evidence: 'Medium' }, critique: 'Could cite more market data.' }],
  ['done', { full_response: 'The positioning draft.' }],
]);

const CUT_STREAM = sse([
  ['metadata', { provider: 'openai', model: 'gpt-5', agent: 'brand_strategist', workflow_step: 'intake' }],
  ['chunk', { text: 'Partial answer' }],
]);

const RESUMED = sse([
  ['chunk', { text: ' continued' }],
  ['done', { full_response: 'Partial answer continued' }],
]);

for (const width of [375, 768, 1440]) {
  test(`composers wrap long text and grow without horizontal scrolling at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    mockWorkspace(page);
    await page.goto('/projects/401');
    for (const mode of ['Brainstorm', 'Chat']) {
      if (mode === 'Chat') await page.getByRole('button', { name: 'Chat', exact: true }).click();
      const composer = page.getByRole('textbox', { name: `${mode} message` });
      await expect(composer).toBeVisible();
      await expect(composer).toHaveCSS('overflow-x', 'hidden');
      const initialHeight = await composer.evaluate(el => el.clientHeight);
      await composer.fill('A long reference https://example.test/' + 'reference'.repeat(80));
      expect(await composer.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
      await composer.fill(Array.from({ length: 20 }, (_, i) => `Brand direction ${i + 1}`).join('\n'));
      await expect.poll(() => composer.evaluate(el => el.clientHeight)).toBeGreaterThan(initialHeight);
      await expect(composer).toHaveCSS('overflow-y', 'auto');
      await expect(page.getByRole('button', { name: 'Send', exact: true })).toBeInViewport();
      await composer.fill('A short draft');
      await expect.poll(() => composer.evaluate(el => el.clientHeight)).toBe(initialHeight);
      await composer.press('Shift+Enter');
      await expect(composer).toHaveValue('A short draft\n');
      await page.screenshot({ path: test.info().outputPath(`${mode.toLowerCase()}-composer-${width}.png`) });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
  });
}

test('composer refits a preserved draft after resizing a hidden conversation', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  mockWorkspace(page);
  await page.goto('/projects/401');
  const composer = page.getByRole('textbox', { name: 'Brainstorm message' });
  const draft = 'A thoughtful brand direction grounded in the site and its surrounding neighbourhood. '.repeat(5);
  await composer.fill(draft);
  const desktopHeight = await composer.evaluate(el => el.clientHeight);
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  await page.setViewportSize({ width: 375, height: 900 });
  await page.getByRole('button', { name: 'Brainstorm', exact: true }).click();
  await expect(composer).toHaveValue(draft);
  await expect.poll(() => composer.evaluate(el => el.clientHeight)).toBeGreaterThan(desktopHeight);
  expect(await composer.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect.poll(() => composer.evaluate(el => el.clientHeight)).toBe(desktopHeight);
});

function mockWorkspace(page: Page, opts: { stream?: string; resume?: string; saved?: number } = {}) {
  const saved = opts.saved ?? 0;
  page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev' };
    else if (path === '/projects/401') body = project;
    else if (path === '/projects/401/outputs' && method === 'GET') body = [];
    else if (path === '/projects/401/outputs' && method === 'POST') { (opts.saved as number) = (opts.saved ?? 0) + 1; body = { id: 900 + (opts.saved as number), ...route.request().postDataJSON() }; }
    else if (path === '/projects/401/workflow') body = [{ id: 1, step_key: 'intake', label: 'Intake', status: 'active', order_index: 0 }];
    else if (path === '/projects/401/brief') body = { content_markdown: '', content_json: '{}' };
    else if (path === '/projects/401/brief-fields') body = { fields: [], project_type: 'hotel' };
    else if (path === '/projects/401/brief/versions') body = [];
    else if (path === '/projects/401/decisions') body = [];
    else if (path === '/projects/401/chat/stream' && method === 'POST') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: opts.stream ?? FULL_STREAM });
    else if (path === '/projects/401/chat/stream/resume' && method === 'GET') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: opts.resume ?? RESUMED });
    else if (path === '/projects/401/chat/threads') body = [{ id: 9, project_id: 401, workflow_step: 'intake', title: 'Chat', is_archived: false, message_count: 0, created_at: '', updated_at: '' }];
    else if (/^\/projects\/401\/chat\/threads/.test(path)) body = { id: 9 };
    else if (path === '/projects/401/chat/messages') body = [];
    else if (path === '/projects/401/outputs/events') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: ': connected\n\n' });
    else if (path === '/projects/401/feedback') body = [];
    else if (path === '/projects/401/source-materials') body = [];
    else if (path === '/projects/401/next-step') body = { step_key: 'intake', label: 'Intake', suggestion: '', suggestions: [], context: {} };
    else if (path === '/models') body = [];
    else if (path === '/hermes/status') body = { enabled: false, mode: 'off', streaming_mode: 'off' };
    else if (path === '/provider-keys') body = [{ id: 1, provider: 'openai', is_default: true, default_model: 'gpt-5' }];
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
}

test('assistant message renders validation warnings and critique badges', async ({ page }) => {
  mockWorkspace(page);
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  const composer = page.getByRole('textbox', { name: 'Chat message' });
  await composer.fill('Draft positioning');
  await composer.press('Enter');
  await expect(page.getByText('Needs attention')).toBeVisible();
  await expect(page.getByText('Consider the luxury segment more carefully')).toBeVisible();
  await expect(page.getByText('Missing section: audience')).toBeVisible();
  await expect(page.getByText('clarity: Strong')).toBeVisible();
  await expect(page.getByText('evidence: Medium')).toBeVisible();
  await page.getByText('Self-critique notes').click();
  await expect(page.getByText('Could cite more market data.')).toBeVisible();
});

test('every finished assistant message offers save as output', async ({ page }) => {
  const state = { saved: 0 };
  mockWorkspace(page, state as {saved:number});
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  const composer = page.getByRole('textbox', { name: 'Chat message' });
  await composer.fill('First question');
  await composer.press('Enter');
  await expect(page.getByText('clarity: Strong')).toBeVisible();
  await composer.fill('Second question');
  await composer.press('Enter');
  await expect(page.getByRole('button', { name: 'Save as output' })).toHaveCount(2);
  await page.getByRole('button', { name: 'Save as output' }).first().click();
  await expect.poll(() => state.saved).toBe(1);
});

test('cut stream offers resume which completes the response', async ({ page }) => {
  mockWorkspace(page, { stream: CUT_STREAM });
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  const composer = page.getByRole('textbox', { name: 'Chat message' });
  await composer.fill('Tell me something');
  await composer.press('Enter');
  await expect(page.getByText('The response was cut off before it finished.')).toBeVisible();
  await page.getByRole('button', { name: 'Resume' }).click();
  await expect(page.getByText('Partial answer continued')).toBeVisible();
});

test('a terminal provider error preserves the request and offers retry instead of resume', async ({ page }) => {
  const message = 'The AI connection ended before the answer was complete. Please retry this message.';
  mockWorkspace(page, { stream: sse([
    ['chunk', { text: 'A partial answer.' }],
    ['error', { error: message }],
  ]) });
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  const composer = page.getByRole('textbox', { name: 'Chat message' });
  await composer.fill('Which names have pronunciation risks?');
  await composer.press('Enter');
  await expect(page.getByText(message, { exact: true })).toBeVisible();
  await expect(composer).toHaveValue('Which names have pronunciation risks?');
  await expect(page.getByRole('button', { name: 'Resume', exact: true })).toBeHidden();
  await expect(page.getByRole('button', { name: 'Retry', exact: true })).toBeVisible();
});

test('a terminal resume error offers retry and preserves a newly typed request', async ({ page }) => {
  const message = 'This response did not finish. Please retry the message.';
  mockWorkspace(page, { stream: CUT_STREAM, resume: sse([['error', { error: message }]]) });
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  const composer = page.getByRole('textbox', { name: 'Chat message' });
  await composer.fill('The original request');
  await composer.press('Enter');
  await expect(page.getByRole('button', { name: 'Resume', exact: true })).toBeVisible();
  await composer.fill('My next request');
  await page.getByRole('button', { name: 'Resume', exact: true }).click();
  await expect(page.getByText(message, { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Resume', exact: true })).toBeHidden();
  await expect(page.getByRole('button', { name: 'Retry', exact: true })).toBeVisible();
  await expect(composer).toHaveValue('My next request');
});

test('a provider failure before any text does not create an empty saved-answer card', async ({ page }) => {
  mockWorkspace(page, { stream: sse([['error', { error: 'No available AI provider is connected.' }]]) });
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  const composer = page.getByRole('textbox', { name: 'Chat message' });
  await composer.fill('Draft a direction');
  await composer.press('Enter');
  await expect(page.getByText('No available AI provider is connected.', { exact: true })).toBeVisible();
  await expect(composer).toHaveValue('Draft a direction');
  await expect(page.getByRole('button', { name: 'Save as output', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Retry', exact: true })).toBeVisible();
});

test('an incomplete automatic review keeps the draft and shows no invented score', async ({ page }) => {
  mockWorkspace(page, { stream: sse([
    ['chunk', { text: 'The completed positioning draft.' }],
    ['critique', { status: 'timed_out', scores: {}, critique: 'Automatic review timed out.' }],
    ['done', { full_response: 'The completed positioning draft.' }],
  ]) });
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  await page.getByRole('textbox', { name: 'Chat message' }).fill('Draft positioning');
  await page.getByRole('textbox', { name: 'Chat message' }).press('Enter');
  await expect(page.getByText('The completed positioning draft.', { exact: true })).toBeVisible();
  await expect(page.getByText('Automatic review incomplete. Review this draft before sharing it.', { exact: true })).toBeVisible();
  await expect(page.getByText('clarity: Strong')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Save as output', exact: true })).toBeVisible();
});

test('a failed automatic revision restores the first draft without claiming improvement', async ({ page }) => {
  mockWorkspace(page, { stream: sse([
    ['chunk', { text: 'The first complete draft.' }],
    ['regenerate', { message: 'Improving the draft' }],
    ['chunk', { text: 'An interrupted revision' }],
    ['regenerate_failed', { message: 'Automatic revision did not finish. The original draft is kept.' }],
    ['done', { full_response: 'The first complete draft.' }],
  ]) });
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Chat', exact: true }).click();
  await page.getByRole('textbox', { name: 'Chat message' }).fill('Draft positioning');
  await page.getByRole('textbox', { name: 'Chat message' }).press('Enter');
  await expect(page.getByText('The first complete draft.', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Automatic revision did not finish. The original draft is kept.', { exact: true })).toBeVisible();
  await expect(page.getByText('Improved after self-critique.', { exact: true })).toHaveCount(0);
});
