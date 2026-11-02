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
