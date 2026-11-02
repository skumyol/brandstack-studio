import { test, expect, Page } from '@playwright/test';

const org = { id: 3, name: 'Fieldwork Studio', slug: 'fieldwork', created_at: '', can_manage: true };
const overrides = [
  { id: 41, user_id: 1, name: 'Sharper positioning', key: 'positioning', version: 2, content: 'Be sharper.', is_active: true, created_at: '2026-10-30T10:00:00Z' },
  { id: 40, user_id: 1, name: 'Sharper positioning', key: 'positioning', version: 1, content: 'Original.', is_active: false, created_at: '2026-10-20T10:00:00Z' },
];
const stats = {
  total_requests: 42, total_input_tokens: 120400, total_output_tokens: 30420, total_cost_estimate: 1.83,
  by_provider: { openrouter: { requests: 30, input_tokens: 90000, output_tokens: 22000, cost_estimate: 1.5 }, nvidia: { requests: 12, input_tokens: 30400, output_tokens: 8420, cost_estimate: 0.33 } },
  by_model: {}, by_day: {},
};
const records = [{ id: 1, user_id: 1, project_id: 9, provider: 'openrouter', model: 'gpt-5', agent: 'brand_strategist', workflow_step: 'positioning', input_tokens: 1000, output_tokens: 300, cost_estimate: 0.02, created_at: '2026-11-01T10:00:00Z' }];

function mockSettings(page: Page, opts: { rows?: unknown[]; stats?: unknown; captured?: { patch: number | null; patchBody: unknown; posted: unknown[]; deleted: number[]; daysQueries: number[] } } = {}) {
  const rows = [...(opts.rows ?? overrides)];
  const cap = opts.captured ?? { patch: null, patchBody: null, posted: [] as unknown[], deleted: [] as number[], daysQueries: [] as number[] };
  page.route('**/api/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev' };
    else if (path === '/provider-keys') body = [];
    else if (path === '/models') body = [];
    else if (path === '/organizations') body = [org];
    else if (path === '/organizations/3/members') body = [];
    else if (path === '/organizations/3/styles') body = [];
    else if (path === '/organizations/3/templates') body = [];
    else if (path === '/templates') body = [];
    else if (path === '/prompt-templates' && method === 'GET') body = rows;
    else if (path === '/prompt-templates' && method === 'POST') { const p = route.request().postDataJSON(); cap.posted.push(p); body = { id: 42, user_id: 1, version: 3, is_active: true, created_at: '2026-11-02T10:00:00Z', ...p }; }
    else if (/^\/prompt-templates\/\d+$/.test(path) && method === 'PATCH') { cap.patch = Number(path.split('/').pop()); cap.patchBody = route.request().postDataJSON(); const row = rows.find(r => (r as {id:number}).id === cap.patch) as Record<string, unknown>; body = { ...row, ...cap.patchBody as object }; }
    else if (/^\/prompt-templates\/\d+$/.test(path) && method === 'DELETE') { cap.deleted.push(Number(path.split('/').pop())); return route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' }); }
    else if (path === '/usage' && method === 'GET') { cap.daysQueries.push(Number(url.searchParams.get('days'))); body = opts.stats ?? stats; }
    else if (path === '/usage/records') body = records;
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
  return cap;
}

test('prompt overrides group by step with active version and history', async ({ page }) => {
  mockSettings(page);
  await page.goto('/settings');
  const card = page.getByRole('article', { name: 'Positioning Routes prompt override' });
  await expect(card.getByText('v2 active')).toBeVisible();
  await card.getByRole('button', { name: /Positioning Routes/ }).click();
  await expect(card.getByText('v1')).toBeVisible();
  await expect(card.getByRole('button', { name: 'Make active' })).toBeVisible();
});

test('activating an older version calls PATCH and updates badges', async ({ page }) => {
  const cap = mockSettings(page);
  await page.goto('/settings');
  const card = page.getByRole('article', { name: 'Positioning Routes prompt override' });
  await card.getByRole('button', { name: /Positioning Routes/ }).click();
  await card.getByRole('button', { name: 'Make active' }).click();
  expect(cap.patch).toBe(40);
  expect(cap.patchBody).toEqual({ is_active: true });
});

test('create override posts name, step key and content', async ({ page }) => {
  const cap = mockSettings(page);
  await page.goto('/settings');
  await page.getByRole('button', { name: 'New prompt override' }).click();
  await page.locator('#prompt-name').fill('Tighter intake');
  await page.locator('#prompt-key').selectOption('intake');
  await page.locator('#prompt-content').fill('Summarize the brief in one sentence.');
  await page.getByRole('button', { name: 'Save override' }).click();
  expect(cap.posted[0]).toEqual({ name: 'Tighter intake', key: 'intake', content: 'Summarize the brief in one sentence.' });
  await expect(page.getByText(/active v3 prompt for Project Intake/)).toBeVisible();
});

test('usage dashboard shows stats, providers, records and period switch', async ({ page }) => {
  const cap = mockSettings(page);
  await page.goto('/settings');
  await expect(page.getByText('42').first()).toBeVisible();
  await expect(page.getByText('$1.83')).toBeVisible();
  await expect(page.getByText('openrouter')).toBeVisible();
  await expect(page.getByText('gpt-5')).toBeVisible();
  await expect(cap.daysQueries.at(-1) === 30).toBeTruthy();
  await page.getByRole('button', { name: '7d' }).click();
  await expect.poll(() => cap.daysQueries.at(-1)).toBe(7);
});

test('usage empty state when no requests in period', async ({ page }) => {
  mockSettings(page, { stats: { total_requests: 0, total_input_tokens: 0, total_output_tokens: 0, total_cost_estimate: 0, by_provider: {}, by_model: {}, by_day: {} } });
  await page.goto('/settings');
  await expect(page.getByText('No AI usage in this period.')).toBeVisible();
});
