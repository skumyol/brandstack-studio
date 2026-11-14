import { test, expect, Page } from '@playwright/test';

// Parallel steps, step owners/due dates, My work, studio comments, swatches, and the visual board.
type Step = { id: number; step_key: string; label: string; status: string; order_index: number; assignee_id?: number | null; assignee_name?: string; due_date?: string };
const baseSteps = (): Step[] => [
  { id: 1, step_key: 'intake', label: 'Project Intake', status: 'active', order_index: 0 },
  { id: 2, step_key: 'positioning', label: 'Positioning', status: 'blocked', order_index: 1 },
  { id: 3, step_key: 'naming', label: 'Naming', status: 'blocked', order_index: 2 },
];
const output = { id: 77, project_id: 401, title: 'Palette direction', output_type: 'intake', content_markdown: '# Palette\n\nHarbour ink #1B3A5C with brass #B08D57.\n\n**Primary typeface:** Georgia (serif)', status: 'draft', version: 1, agent_id: 'brand_strategist', model_id: '' };
const image = { id: 950, project_id: 401, title: 'Lobby.png', source_type: 'image', content: '', url: '', file_path: 'lobby.png', mime_type: 'image/png', file_size: 2048 };

async function mockStudio(page: Page, state: { steps: Step[]; comments: { id: number; output_document_id: number; user_id: number; author: string; body: string; created_at: string }[]; patches: unknown[] }) {
  await page.route('**/api/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 5, email: 'ana@example.test', name: 'Ana Lee' };
    if (path === '/projects') body = [{ id: 401, name: 'Morrow House', project_type: 'hotel', stage: 'strategy', status: 'active', market: '', client_name: '', operator_name: '' }];
    if (path === '/work') body = { today: '2026-11-12', steps: [
      { project_id: 401, project_name: 'Morrow House', step_key: 'naming', label: 'Naming', status: 'blocked', assignee_id: 5, assignee_name: 'Ana Lee', mine: true, due_date: '2026-11-10', overdue: true, due_soon: false },
    ], feedback: [{ project_id: 401, project_name: 'Morrow House', open: 3, latest_at: '2026-11-11T10:00:00' }] };
    if (path === '/projects/dashboard/stats') body = { total_outputs: 1, total_messages: 0, total_critiques: 0, projects: [] };
    if (path === '/projects/401') body = { id: 401, name: 'Morrow House', project_type: 'hotel', stage: 'strategy', can_edit: true };
    if (path === '/projects/401/brief') body = { content_json: '{}', content_markdown: '' };
    if (path === '/projects/401/brief-fields') body = { fields: [] };
    if (path === '/projects/401/members') body = [{ id: 5, name: 'Ana Lee', email: 'ana@example.test' }];
    if (path === '/projects/401/workflow') body = state.steps;
    if (path === '/projects/401/outputs') body = [output];
    if (path === '/projects/401/source-materials') body = [image];
    if (path === '/projects/401/next-step') body = { step_key: 'intake', suggestions: [], tips: [] };
    if (path.startsWith('/projects/401/workflow/') && req.method() === 'PATCH') {
      const key = path.split('/')[4];
      const payload = req.postDataJSON();
      state.patches.push({ key, plan: path.endsWith('/plan'), payload });
      state.steps = state.steps.map(s => s.step_key !== key ? s : path.endsWith('/plan')
        ? { ...s, ...('assignee_id' in payload ? { assignee_id: payload.assignee_id, assignee_name: payload.assignee_id ? 'Ana Lee' : '' } : {}), ...('due_date' in payload ? { due_date: payload.due_date || '' } : {}) }
        : { ...s, status: 'in_progress' });
      body = state.steps;
    }
    if (path === '/projects/401/outputs/77/comments') {
      if (req.method() === 'POST') {
        const created = { id: state.comments.length + 1, output_document_id: 77, user_id: 5, author: 'Ana Lee', body: req.postDataJSON().body, created_at: '2026-11-12T09:00:00' };
        state.comments.push(created); body = created;
      } else body = state.comments;
    }
    if (path === '/projects/401/source-materials/board-analysis') body = { content: '# Moodboard read\n\n## Palette\n\nNavy #1B3A5C dominates.', images: ['Lobby.png'], model: 'qwen/qwen3.8-flash' };
    if (path === '/source-materials/950/download') return route.fulfill({ contentType: 'image/png', body: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64') });
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: ': connected\n\n' });
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify(body) });
  });
}

test.beforeEach(async ({ page }) => { await page.setViewportSize({ width: 1440, height: 900 }); });

test('My work lists overdue steps and open client feedback with deep links', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await mockStudio(page, { steps: baseSteps(), comments: [], patches: [] });
  await page.goto('/projects');
  await page.getByRole('button', { name: /My work/ }).click();
  expect(errors).toEqual([]);
  const work = page.getByRole('region', { name: 'My work' });
  await expect(work.getByText('Naming', { exact: true })).toBeVisible();
  await expect(work.getByText('2 days overdue')).toBeVisible();
  await expect(work.getByRole('link', { name: /Naming/ })).toHaveAttribute('href', '/projects/401?step=naming');
  await expect(work.getByText('3 open', { exact: true })).toBeVisible();
});

test('an upcoming step can be opened, planned, and started in parallel', async ({ page }) => {
  const state = { steps: baseSteps(), comments: [], patches: [] as unknown[] };
  await mockStudio(page, state);
  await page.goto('/projects/401');
  const sidebar = page.getByRole('complementary', { name: 'Project workflow' });
  await sidebar.getByRole('button', { name: /Naming/ }).click();
  await sidebar.getByText('Step details',{exact:true}).click();
  await expect(sidebar.getByText('Start this step alongside the current work.',{exact:true})).toBeVisible();
  await sidebar.getByLabel('Step owner').selectOption('5');
  await sidebar.getByLabel('Step due date').fill('2026-12-01');
  await expect(sidebar.getByRole('button', { name: /Naming/ })).toContainText('Ana');
  await sidebar.getByRole('button', { name: 'Start this step now' }).click();
  await expect(sidebar.getByRole('button', { name: /Naming/ })).toContainText('In progress');
  await expect(sidebar.getByRole('button', { name: 'Complete step', exact: true })).toBeVisible();
  expect(state.patches).toEqual(expect.arrayContaining([
    { key: 'naming', plan: true, payload: { assignee_id: 5 } },
    { key: 'naming', plan: true, payload: { due_date: '2026-12-01' } },
    { key: 'naming', plan: false, payload: { status: 'active' } },
  ]));
});

for (const width of [375, 768]) {
  test(`step planning stays visible until opening the workspace at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const state = { steps: baseSteps(), comments: [], patches: [] as unknown[] };
    await mockStudio(page, state);
    await page.goto('/projects/401');
    await page.getByRole('button', { name: 'Workflow', exact: true }).click();
    const sidebar = page.getByRole('complementary', { name: 'Project workflow' });
    await sidebar.getByRole('button', { name: /Naming/ }).click();
  await sidebar.getByText('Step details',{exact:true}).click();
    await expect(sidebar.getByLabel('Step owner')).toBeVisible();
    await sidebar.getByLabel('Step owner').selectOption('5');
    await expect(sidebar.getByLabel('Step owner')).toHaveValue('5');
    await sidebar.getByLabel('Step due date').fill('2026-12-01');
    await expect(sidebar.getByLabel('Step due date')).toHaveValue('2026-12-01');
    expect(state.patches).toEqual([
      { key: 'naming', plan: true, payload: { assignee_id: 5 } },
      { key: 'naming', plan: true, payload: { due_date: '2026-12-01' } },
    ]);
    await sidebar.getByRole('button', { name: 'Open step workspace' }).click();
    await expect(page.getByRole('tab', { name: 'Work', exact: true })).toHaveAttribute('aria-selected', 'true');
    await expect(sidebar).toBeHidden();
    await page.getByRole('button', { name: 'Workflow', exact: true }).click();
    await sidebar.getByText('Step details',{exact:true}).click();
    await expect(sidebar.getByLabel('Step owner')).toHaveValue('5');
    await expect(sidebar.getByLabel('Step due date')).toHaveValue('2026-12-01');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
}

test('outputs show studio-only comments', async ({ page }) => {
  await mockStudio(page, { steps: baseSteps(), comments: [], patches: [] });
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button', { name: 'Comments' }).click();
  const comments = page.getByLabel('Studio comments');
  await expect(comments.getByText('Clients never see these comments')).toBeVisible();
  await comments.getByLabel('Add a studio comment').fill('Brass needs a warmer reference');
  await comments.getByRole('button', { name: 'Post' }).click();
  await expect(comments.getByText('Brass needs a warmer reference')).toBeVisible();
});

test('visual board shows image sources and reads the board with Qwen vision', async ({ page }) => {
  await mockStudio(page, { steps: baseSteps(), comments: [], patches: [] });
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:'Sources',exact:true}).click();
  const panel = page.getByRole('region', { name: 'Source materials' });
  await panel.getByRole('button', { name: 'Visual board (1)' }).click();
  await expect(panel.getByRole('img', { name: 'Lobby.png' })).toBeVisible();
  await panel.getByRole('button', { name: 'Read the board' }).click();
  const read = panel.getByLabel('Moodboard read');
  await expect(read.getByText('#1B3A5C')).toBeVisible();
  await expect(read.getByText(/qwen\/qwen3\.8-flash/)).toBeVisible();
});
