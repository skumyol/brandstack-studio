import { test, expect, Page } from '@playwright/test';

const project = { id: 401, name: 'QA Hotel', project_type: 'hotel', market: 'Singapore', client_name: 'QA', stage: 'strategy', status: 'active' };
const outputs = [{ id: 501, project_id: 401, title: 'Positioning draft', output_type: 'positioning', content_markdown: 'content', status: 'draft', version: 1, agent_id: 'x', model_id: 'mock' }];
const decisions = [
  { id: 61, project_id: 401, decision: 'Position around quiet luxury', rationale: 'Heritage angle was too crowded in this market.', linked_output_ids: '[501]', created_at: '2026-10-31T09:00:00Z' },
];
const exportJobs = [
  { id: 71, project_id: 401, export_type: 'pptx', status: 'completed', file_reference: 'brandstack_deck.pptx', created_at: '2026-11-01T09:00:00Z' },
  { id: 70, project_id: 401, export_type: 'docx', status: 'completed', file_reference: 'brandstack_export.docx', created_at: '2026-10-30T09:00:00Z' },
];

function mockWorkspace(page: Page, opts: { decisions?: unknown[]; jobs?: unknown[]; posted?: unknown[] } = {}) {
  const posted = opts.posted ?? [];
  page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev' };
    else if (path === '/projects/401') body = project;
    else if (path === '/projects/401/outputs') body = outputs;
    else if (path === '/projects/401/workflow') body = [{ id: 1, step_key: 'intake', label: 'Intake', status: 'active', order_index: 0 }];
    else if (path === '/projects/401/brief') body = { content_markdown: '', content_json: '{}' };
    else if (path === '/projects/401/brief-fields') body = { fields: [], project_type: 'hotel' };
    else if (path === '/projects/401/brief/versions') body = [];
    else if (path === '/projects/401/decisions' && method === 'GET') body = opts.decisions ?? decisions;
    else if (path === '/projects/401/decisions' && method === 'POST') { const p = route.request().postDataJSON(); posted.push(p); body = { id: 62, project_id: 401, created_at: '2026-11-02T09:00:00Z', ...p }; }
    else if (path === '/projects/401/export-jobs') body = opts.jobs ?? exportJobs;
    else if (path === '/projects/401/outputs/events') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: ': connected\n\n' });
    else if (path === '/projects/401/feedback') body = [];
    else if (path === '/projects/401/source-materials') body = [];
    else if (path === '/projects/401/next-step') body = { step_key: 'intake', label: 'Intake', suggestion: '', suggestions: [], context: {} };
    else if (path === '/projects/401/chat/threads') body = [];
    else if (path === '/projects/401/chat/messages') body = [];
    else if (path === '/models') body = [];
    else if (path === '/hermes/status') body = { enabled: false, mode: 'off', streaming_mode: 'off' };
    else if (path === '/provider-keys') body = [{ id: 1, provider: 'openai', is_default: true }];
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
  return posted;
}

test('decisions tab lists entries with rationale and linked outputs', async ({ page }) => {
  mockWorkspace(page);
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button', { name: 'Decisions' }).click();
  await expect(page.getByText('Position around quiet luxury')).toBeVisible();
  await expect(page.getByText('Heritage angle was too crowded in this market.')).toBeVisible();
  await expect(page.getByText('Positioning draft')).toBeVisible();
});

test('decision form posts decision, rationale and linked output ids', async ({ page }) => {
  const posted = mockWorkspace(page);
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button', { name: 'Decisions' }).click();
  await page.getByRole('button', { name: 'Log a decision' }).click();
  await page.locator('#decision-text').fill('Go with route B');
  await page.locator('#decision-rationale').fill('Route A felt generic.');
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Save decision' }).click();
  expect(posted[0]).toEqual({ decision: 'Go with route B', rationale: 'Route A felt generic.', linked_output_ids: [501] });
  await expect(page.getByText('Go with route B')).toBeVisible();
});

test('decisions empty state when none recorded', async ({ page }) => {
  mockWorkspace(page, { decisions: [] });
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button', { name: 'Decisions' }).click();
  await expect(page.getByText('No decisions yet.')).toBeVisible();
});

test('export drawer shows export job history', async ({ page }) => {
  mockWorkspace(page);
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button', { name: 'Export' }).click();
  await expect(page.getByText('Export history')).toBeVisible();
  await expect(page.getByText('brandstack_deck.pptx')).toBeVisible();
  await expect(page.getByText('brandstack_export.docx')).toBeVisible();
  await expect(page.getByText('completed').first()).toBeVisible();
});

test('export history empty state', async ({ page }) => {
  mockWorkspace(page, { jobs: [] });
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button', { name: 'Export' }).click();
  await expect(page.getByText('No exports yet.')).toBeVisible();
});
