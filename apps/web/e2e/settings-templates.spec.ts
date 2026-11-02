import { test, expect, Page } from '@playwright/test';

const org = { id: 3, name: 'Fieldwork Studio', slug: 'fieldwork', created_at: '', can_manage: true };
const styles = [{ id: 11, org_id: 3, name: 'Editorial warm', font: 'Georgia', accent: '#365B47', grid: '12-column', margin: 48 }];
const orgTemplates = [{ id: 21, org_id: 3, name: 'Hotel sprint', project_type: 'hotel', workflow_steps_json: JSON.stringify([{ step_key: 'intake', label: 'Intake' }, { step_key: 'audit', label: 'Audit' }]), brief_template_json: '{}' }];
const globalTemplates = [{ id: 20, org_id: null, name: 'Starter', project_type: 'retail', workflow_steps_json: '[]', brief_template_json: '{}' }];

function mockSettings(page: Page, opts: { styleRows?: unknown[]; deleted?: number[] } = {}) {
  const styleRows = [...(opts.styleRows ?? styles)];
  const templateRows = [...orgTemplates];
  const posted: unknown[] = [];
  page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev' };
    else if (path === '/provider-keys') body = [];
    else if (path === '/models') body = [];
    else if (path === '/organizations') body = [org];
    else if (path === '/organizations/3/members') body = [];
    else if (path === '/organizations/3/styles' && method === 'GET') body = styleRows;
    else if (path === '/organizations/3/styles' && method === 'POST') { const p = route.request().postDataJSON(); posted.push(p); body = { id: 12, org_id: 3, ...p }; }
    else if (/^\/styles\/\d+$/.test(path) && method === 'PATCH') { const p = route.request().postDataJSON(); const id = Number(path.split('/').pop()); posted.push(p); body = { id, org_id: 3, ...p }; }
    else if (/^\/styles\/\d+$/.test(path) && method === 'DELETE') { (opts.deleted ??= []).push(Number(path.split('/').pop())); return route.fulfill({ status: 204, body: '' }); }
    else if (path === '/organizations/3/templates') body = templateRows;
    else if (path === '/organizations/3/templates' && method === 'POST') body = { id: 22, org_id: 3, ...route.request().postDataJSON() };
    else if (path === '/templates') body = globalTemplates;
    else if (path === '/organizations/3/branding') body = org;
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
  return { posted };
}

function mockProjects(page: Page) {
  let createBody: Record<string, unknown> | null = null;
  page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev' };
    else if (path === '/projects' && method === 'GET') body = [];
    else if (path === '/projects' && method === 'POST') { createBody = route.request().postDataJSON(); body = { id: 99, ...createBody }; }
    else if (path === '/projects/dashboard/stats') body = { total_outputs: 0, total_messages: 0, total_critiques: 0, projects: [] };
    else if (path === '/organizations') body = [org];
    else if (path === '/organizations/3/styles') body = styles;
    else if (path === '/organizations/3/templates') body = orgTemplates;
    else if (path === '/templates') body = globalTemplates;
    else if (path === '/projects/from-template' && method === 'POST') { createBody = { ...route.request().postDataJSON(), via_template: true }; body = { id: 99, ...createBody }; }
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
  return { body: () => createBody };
}

test('settings lists style profiles and creates a new one', async ({ page }) => {
  const m = mockSettings(page);
  await page.goto('/settings');
  await expect(page.getByText('Editorial warm')).toBeVisible();
  await expect(page.getByText('Georgia · #365B47 · 12-column · 48px margin')).toBeVisible();
  await page.getByRole('button', { name: 'New style profile' }).click();
  await page.locator('#style-name').fill('Minimal ink');
  await page.getByRole('button', { name: 'Create profile' }).click();
  await expect(page.getByText('Style profile created.')).toBeVisible();
  expect(m.posted[0]).toMatchObject({ name: 'Minimal ink', font: 'Georgia', grid: '12-column', margin: 48 });
});

test('settings edits and deletes a style profile', async ({ page }) => {
  const deleted: number[] = [];
  mockSettings(page, { deleted });
  await page.goto('/settings');
  await page.getByRole('button', { name: 'Edit Editorial warm' }).click();
  await page.locator('#style-name').fill('Editorial warm v2');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Style profile updated.')).toBeVisible();
  const deleteButton = page.getByRole('button', { name: 'Delete Editorial warm v2' });
  await deleteButton.click();
  await deleteButton.click();
  expect(deleted).toEqual([11]);
  await expect(page.getByText('Style profile deleted.')).toBeVisible();
});

test('settings lists global and studio templates', async ({ page }) => {
  mockSettings(page);
  await page.goto('/settings');
  await expect(page.getByText('Built-in')).toBeVisible();
  await expect(page.getByText('Starter')).toBeVisible();
  await expect(page.getByText('Hotel sprint')).toBeVisible();
  await expect(page.getByText('hotel · 2 steps')).toBeVisible();
});

test('new project form offers templates and style, from-template POST', async ({ page }) => {
  const m = mockProjects(page);
  await page.goto('/projects');
  await page.getByRole('button', { name: /New Project/ }).click();
  await page.locator('#project-organization').selectOption('3');
  const templateSelect = page.locator('#project-template');
  await expect(templateSelect).toBeVisible();
  await expect(page.locator('#project-style')).toBeVisible();
  await templateSelect.selectOption('21');
  await expect(page.locator('#project-type')).toHaveValue('hotel');
  await page.locator('#project-style').selectOption('11');
  await page.locator('#project-name').fill('Templated Project');
  await page.getByRole('button', { name: 'Create', exact: true }).click();
  await page.waitForURL('**/projects/99');
  expect(m.body()).toMatchObject({ template_id: 21, style_profile_id: 11, org_id: 3, via_template: true });
});

test('new project without template uses plain POST with style_profile_id', async ({ page }) => {
  const m = mockProjects(page);
  await page.goto('/projects');
  await page.getByRole('button', { name: /New Project/ }).click();
  await page.locator('#project-organization').selectOption('3');
  await page.locator('#project-style').selectOption('11');
  await page.locator('#project-name').fill('Plain Project');
  await page.getByRole('button', { name: 'Create', exact: true }).click();
  await page.waitForURL('**/projects/99');
  const body = m.body()!;
  expect(body.style_profile_id).toBe(11);
  expect(body.template_id).toBeUndefined();
});
