import { test, expect, Page } from '@playwright/test';

const names = ['Morrow House', 'Common Ground', 'Harbour Quarter', 'The Linden', 'Field & Form', 'Northbank'];
const projects = Array.from({ length: 24 }, (_, index) => ({
  id: 401 + index, name: `${names[index % names.length]}${index >= names.length ? ` ${Math.floor(index / names.length) + 1}` : ''}`,
  project_type: ['hotel', 'retail', 'place'][index % 3], stage: 'strategy', status: 'active',
  market: ['Singapore', 'Hong Kong', 'London'][index % 3], client_name: 'Fieldwork Group', operator_name: '',
}));

async function mockProjects(page: Page, options: { empty?: boolean; statsFail?: boolean } = {}) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, name: 'Ana Lee', email: 'ana@example.test' };
    if (path === '/projects') body = options.empty ? [] : projects;
    if (path === '/projects/dashboard/stats') {
      if (options.statsFail) return route.fulfill({ status: 503, json: { detail: 'Statistics unavailable' } });
      body = { total_outputs: 64, total_messages: 180, total_critiques: 22, projects: projects.map((project, index) => ({
        ...project, active_step: ['Positioning', 'Brand story', 'Naming'][index % 3], progress_pct: 25 + index,
        completed_steps: 4, total_steps: 16, output_count: index + 2, message_count: 8, last_activity: '2026-11-14T10:00:00',
      })) };
    }
    if (path === '/work') body = {
      today: '2026-11-14', steps: Array.from({ length: 8 }, (_, index) => ({
        project_id: projects[index].id, project_name: projects[index].name, step_key: 'naming', label: 'Naming',
        status: 'in_progress', mine: true, due_date: index < 3 ? '2026-11-12' : '2026-11-15', overdue: index < 3, due_soon: index >= 3,
      })), feedback: projects.slice(0, 5).map(project => ({ project_id: project.id, project_name: project.name, open: 3, latest_at: '2026-11-14T10:00:00' })),
    };
    return route.fulfill({ json: body });
  });
}

for (const viewport of [{ width: 375, height: 812 }, { width: 768, height: 1024 }, { width: 1280, height: 720 }, { width: 1366, height: 768 }, { width: 1440, height: 900 }]) {
  test(`project collection fits ${viewport.width}x${viewport.height} and every project remains reachable`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    await mockProjects(page);
    await page.goto('/projects');
    await expect(page.getByRole('link', { name: /Morrow House/ }).first()).toBeVisible();
    await page.screenshot({ path: `/tmp/brandstack-projects-${viewport.width}.png` });
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(viewport.height);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
    const collection = page.getByRole('region', { name: 'Project collection' });
    const reached: string[] = [];
    for (let pageNumber = 0; pageNumber < projects.length; pageNumber++) {
      const rows = collection.locator('a.project-row');
      const count = await rows.count();
      expect(count).toBeGreaterThan(0);
      for (const row of await rows.all()) {
        await expect(row).toBeInViewport({ ratio: 1 });
        reached.push((await row.getAttribute('href'))!);
      }
      const next = page.getByRole('button', { name: 'Next page', exact: true });
      await expect(next).toBeInViewport();
      if (await next.isDisabled()) break;
      await next.click();
    }
    expect(reached).toEqual(projects.map(project => `/projects/${project.id}`));
    await page.getByRole('searchbox', { name: 'Search projects' }).fill('Common Ground');
    await expect(collection.locator('a.project-row').first()).toContainText('Common Ground');
    await expect(page.getByRole('button', { name: 'Previous page', exact: true })).toBeDisabled();
    await page.screenshot({ path: testInfo.outputPath(`projects-${viewport.width}.png`) });
  });
}

test('project creation is a focused dialog that preserves a cancelled draft and returns focus', async ({ page }) => {
  await mockProjects(page);
  await page.goto('/projects');
  const trigger = page.getByRole('button', { name: '+ New project', exact: true });
  await trigger.click();
  const dialog = page.getByRole('dialog', { name: 'New project', exact: true });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel('Name', { exact: true }).fill('Keep my project draft');
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await trigger.click();
  await expect(dialog.getByLabel('Name', { exact: true })).toHaveValue('Keep my project draft');
});

test('work and feedback stay available in a focused dialog', async ({ page }) => {
  await mockProjects(page);
  await page.goto('/projects');
  const trigger = page.getByRole('button', { name: /My work/ });
  await trigger.click();
  const dialog = page.getByRole('dialog', { name: 'My work', exact: true });
  await expect(dialog.getByRole('link', { name: /Naming/ })).toHaveCount(8);
  await expect(dialog.getByText('3 open', { exact: true })).toHaveCount(5);
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
});

test('resizing clamps pagination and filters recover from the last page', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await mockProjects(page);
  await page.goto('/projects');
  await expect(page.getByRole('region', { name: 'Project collection' }).locator('a.project-row').first()).toContainText('Morrow House');
  const next = page.getByRole('button', { name: 'Next page', exact: true });
  for (let index = 0; index < projects.length && !await next.isDisabled(); index++) await next.click();
  await expect(next).toBeDisabled();
  await page.setViewportSize({ width: 1440, height: 900 });
  const collection = page.getByRole('region', { name: 'Project collection' });
  await expect(collection.locator('a.project-row').last()).toContainText('Northbank 4');
  await expect(collection.locator('a.project-row').last()).toBeInViewport({ ratio: 1 });
  await page.getByRole('combobox', { name: 'Filter projects by type' }).selectOption('hotel');
  await expect(page.getByRole('button', { name: 'Previous page', exact: true })).toBeDisabled();
  await expect(collection.locator('a.project-row').first()).toContainText('Morrow House');
  await page.getByRole('searchbox', { name: 'Search projects' }).fill('No matching project');
  await expect(page.getByText('No projects match this filter.')).toBeVisible();
  await page.getByRole('button', { name: 'Clear filters', exact: true }).click();
  await expect(page.getByRole('searchbox', { name: 'Search projects' })).toBeFocused();
  await expect(collection.locator('a.project-row').first()).toContainText('Morrow House');
});

test('empty collection fits a small screen and offers project creation', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await mockProjects(page, { empty: true });
  await page.goto('/projects');
  await expect(page.getByRole('heading', { name: 'No projects yet' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start a project', exact: true })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(667);
  await page.getByRole('button', { name: 'Start a project', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'New project', exact: true })).toBeVisible();
});
