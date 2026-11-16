import { test, expect } from '@playwright/test';
import { mock, rec } from './helpers/intelligence-mock';

test.beforeEach(async ({ page }) => { await page.setViewportSize({ width: 1440, height: 900 }); });

test('chat-first view keeps chat in focus with a collapsible project panel', async ({ page }) => {
  await mock(page, { records: [rec({ id: 1, subject: 'rooms', category: 'fact', content: '180 guestrooms', status: 'accepted', authority: 'user_stated' })] });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await expect(panel).toBeVisible();
  await expect(panel.getByText('180 guestrooms')).toBeVisible();
  await expect(page.getByRole('textbox').first()).toBeVisible();
  await page.getByRole('button', { name: 'Hide panel' }).click();
  await expect(panel).toBeHidden();
  await page.getByRole('button', { name: 'Project panel' }).click();
  await expect(panel).toBeVisible();
});

test('classic view stays the default and can switch', async ({ page }) => {
  await mock(page);
  await page.goto('/projects/401');
  await expect(page.getByRole('tab', { name: 'Brief', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Chat-first view' }).click();
  await expect(page.getByRole('complementary', { name: 'Project panel' })).toBeVisible();
  await page.getByRole('button', { name: 'Classic view' }).click();
  await expect(page.getByRole('tab', { name: 'Brief', exact: true })).toBeVisible();
});

test('a conflicting proposal is reviewed in the panel and accepting sends a revision-checked patch', async ({ page }) => {
  const calls = await mock(page, { records: [
    rec({ id: 1, subject: 'positioning', category: 'decision', content: 'Territory B', status: 'accepted', authority: 'user_confirmed' }),
    rec({ id: 2, subject: 'positioning', category: 'decision', content: 'Territory A', status: 'proposed', authority: 'inferred', conflicts_with_id: 1, created_by: 'memory_curator' })] });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await expect(panel.getByRole('tab', { name: /Items to review/ })).toContainText('1');
  await panel.getByRole('tab', { name: /Items to review/ }).click();
  await expect(panel.getByText(/This would replace: “Territory B”/)).toBeVisible();
  await expect(panel.getByText(/you confirmed it earlier/)).toBeVisible();
  await panel.getByRole('button', { name: 'Use this instead' }).click();
  await expect.poll(() => calls.find(c => c.path.endsWith('/knowledge/patch'))?.body).toMatchObject({ base_revision: 3, ops: [{ op: 'accept', target_id: 2 }] });
});

test('background agent activity appears as a plain-language note', async ({ page }) => {
  await mock(page, { eventsAfterFirstPoll: [{ id: 8, type: 'research.run.done', payload: { findings: 3 }, created_at: '' }] });
  await page.goto('/projects/401?view=chat');
  await expect(page.getByText('Research completed: 3 sourced findings')).toBeVisible({ timeout: 10000 });
});

test('dropping a file adds it to the project and shows processing status through to ready', async ({ page }) => {
  await mock(page);
  await page.goto('/projects/401?view=chat');
  await expect(page.getByRole('complementary', { name: 'Project panel' })).toBeVisible();
  await page.evaluate(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(['%PDF-1.4 test'], 'brief.pdf', { type: 'application/pdf' }));
    document.querySelector('main')!.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  });
  const tray = page.getByRole('list', { name: 'Uploaded files' });
  await expect(tray.getByText('brief.pdf')).toBeVisible();
  await expect(tray.getByText(/Reading… 1\//)).toBeVisible({ timeout: 8000 });
  await expect(tray.getByText('Ready · 2 pages read')).toBeVisible({ timeout: 10000 });
});

test('unsupported dropped files are explained rather than ignored', async ({ page }) => {
  await mock(page);
  await page.goto('/projects/401?view=chat');
  await expect(page.getByRole('complementary', { name: 'Project panel' })).toBeVisible();
  await page.evaluate(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(['x'], 'archive.zip', { type: 'application/zip' }));
    document.querySelector('main')!.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  });
  await expect(page.getByText(/unsupported file type/)).toBeVisible();
});

test('lead-proposed research waits for approval; approving calls the API', async ({ page }) => {
  const calls = await mock(page, { jobs: [{ id: 5, kind: 'research.run', status: 'awaiting_approval', attempts: 0, error: '', result: {}, created_at: '', updated_at: '' }] });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await panel.getByRole('tab', { name: /Items to review/ }).click();
  await expect(panel.getByText(/Research is waiting for your OK/)).toBeVisible();
  await panel.getByRole('button', { name: 'Approve' }).click();
  await expect.poll(() => calls.some(c => c.path === '/projects/401/jobs/5/approve' && c.method === 'POST')).toBe(true);
});

test('research notes show cited findings and the evidence-only label', async ({ page }) => {
  await mock(page, { research: [{ id: 1, question: 'Lisbon ADR trend', status: 'done', summary: 'Rates rose.', findings: [{ claim: 'ADR rose 8%', source_ids: [1], confidence: 'high', evidence: ['primary'] }], sources: [{ id: 1, url: 'https://tourism.gov.pt/r', title: 'Report', snippet: '', evidence_type: 'primary', retrieved_at: '2026-11-15' }], contradictions: [], gaps: ['Locals spend unknown'], implications: [], unsupported: [], researched_on: '2026-11-15', status_note: '' }] });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await panel.getByRole('tab', { name: 'Research & sources' }).click();
  await expect(panel.getByText('ADR rose 8%')).toBeVisible();
  await expect(panel.getByRole('link', { name: '[1]' })).toHaveAttribute('href', 'https://tourism.gov.pt/r');
  await expect(panel.getByText(/evidence only, not a conclusion/)).toBeVisible();
  await expect(panel.getByText(/Locals spend unknown/)).toBeVisible();
});

test('deliverable editing saves a single section against the current version', async ({ page }) => {
  const art = { id: 3, kind: 'positioning', title: 'Territory B', status: 'drafting', direction_group: 'positioning', version: 2, stale: false, stale_reason: '', decision_reason: '', created_by: 'lead_strategist', updated_at: '2026-11-15T10:00:00',
    sections: [{ id: 's1', title: 'Idea', body: 'Social elegance.', status: 'draft' }, { id: 's2', title: 'Weakness', body: 'Hard to scale.', status: 'accepted' }], critiques: [] };
  const calls = await mock(page, { artifacts: [art] });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await panel.getByRole('tab', { name: 'Deliverables' }).click();
  await panel.getByRole('button', { name: 'Open Territory B' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Positioning · version 2 · Drafting')).toBeVisible();
  await expect(dialog.getByText('Accepted', { exact: true })).toBeVisible();
  await dialog.getByLabel('Idea text').fill('Social elegance for locals first.');
  await dialog.getByRole('button', { name: 'Save section' }).first().click();
  await expect.poll(() => calls.find(c => c.method === 'PATCH')?.body).toEqual({ body: 'Social elegance for locals first.', base_version: 2 });
});

test('saving and reviewing a section preserves drafts in other sections', async ({ page }) => {
  const art = { id: 3, kind: 'positioning', title: 'Draft preservation', status: 'drafting', version: 1,
    stale: false, sections: [{ id: 's1', title: 'Idea', body: 'Original idea', status: 'draft' },
      { id: 's2', title: 'Audience', body: 'Original audience', status: 'draft' }], critiques: [] };
  await mock(page, { artifacts: [art] });
  await page.route('**/api/projects/401/artifacts/3/sections/s1', async route => {
    const body = route.request().postDataJSON();
    art.sections[0].body = body.body;
    art.version++;
    await route.fulfill({ json: art });
  });
  await page.route('**/api/projects/401/artifacts/3/sections/s1/accept', async route => {
    art.sections[0].status = 'accepted';
    art.version++;
    await route.fulfill({ json: art });
  });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await panel.getByRole('tab', { name: 'Deliverables' }).click();
  await panel.getByRole('button', { name: 'Open Draft preservation' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Idea text').fill('Saved idea');
  await dialog.getByLabel('Audience text').fill('Unsaved audience');
  await dialog.getByRole('button', { name: 'Save section' }).first().click();
  await expect(dialog.getByText(/version 2/)).toBeVisible();
  await expect(dialog.getByLabel('Audience text')).toHaveValue('Unsaved audience');
  await dialog.getByRole('button', { name: 'Accept section' }).first().click();
  await expect(dialog.getByText(/version 3/)).toBeVisible();
  await expect(dialog.getByLabel('Audience text')).toHaveValue('Unsaved audience');
  await dialog.getByRole('button', { name: 'Ask for critique' }).click();
  await expect(dialog.getByRole('button', { name: 'Ask for critique' })).toBeEnabled();
  await expect(dialog.getByLabel('Audience text')).toHaveValue('Unsaved audience');
});

test('a stale deliverable is flagged for review, never silently rewritten', async ({ page }) => {
  const art = { id: 4, kind: 'narrative', title: 'Brand story', status: 'approved', direction_group: '', version: 1, stale: true, stale_reason: "'Territory A' was replaced by 'Territory B'", decision_reason: '', created_by: 'user', updated_at: '2026-11-15T10:00:00' };
  await mock(page, { artifacts: [art] });
  await page.goto('/projects/401?view=chat');
  const panel = page.getByRole('complementary', { name: 'Project panel' });
  await panel.getByRole('tab', { name: /Items to review/ }).click();
  await expect(panel.getByText('“Brand story” may be out of date.')).toBeVisible();
  await expect(panel.getByText(/was replaced by/)).toBeVisible();
  await expect(panel.getByRole('button', { name: 'Keep as is' })).toBeVisible();
});

test('the project panel is a dialog on phones and the page does not scroll sideways', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await mock(page, { records: [rec({ id: 1, subject: 'rooms', category: 'fact', content: '180 guestrooms', status: 'accepted', authority: 'user_stated' })] });
  await page.goto('/projects/401?view=chat');
  await expect(page.getByRole('complementary', { name: 'Project panel' })).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Project panel' }).click();
  await expect(page.getByRole('dialog').getByText('180 guestrooms')).toBeVisible();
});

test('AI team settings: shadow mode explained and changes saved per role', async ({ page }) => {
  const calls = await mock(page);
  await page.goto('/settings');
  const curator = page.getByRole('article', { name: 'Memory Curator' });
  await curator.getByRole('button', { name: /Memory Curator/ }).click();
  await expect(curator.getByText(/without changing project knowledge/)).toBeVisible();
  await curator.getByLabel('Run mode').selectOption('apply');
  await curator.getByRole('button', { name: 'Save changes' }).click();
  await expect.poll(() => calls.find(c => c.path === '/agent-settings/memory_curator' && c.method === 'PUT')?.body).toMatchObject({ mode: 'apply', provider: 'openrouter' });
  const embedding = page.getByRole('article', { name: 'Embeddings' });
  await embedding.getByRole('button', { name: /Embeddings/ }).click();
  await expect(embedding.getByLabel('Embedding model')).toHaveValue('qwen/qwen3-embedding-8b');
});

test('a long document that is only partly read says so and offers to continue', async ({ page }) => {
  const calls = await mock(page);
  let reprocessed: unknown;
  await page.route('**/api/projects/401/sources/77/status', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ source_id: 77, state: 'partial', pages: [], failed_pages: [], pending_pages: [41, 42], pages_done: 40, pages_total: 42 }) }));
  await page.route('**/api/projects/401/sources/77/reprocess', route => { reprocessed = route.request().postDataJSON(); return route.fulfill({ contentType: 'application/json', body: '{"job_id": 9}' }); });
  await page.goto('/projects/401?view=chat');
  await expect(page.getByRole('complementary', { name: 'Project panel' })).toBeVisible();
  await page.evaluate(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(['%PDF-1.4 test'], 'long.pdf', { type: 'application/pdf' }));
    document.querySelector('main')!.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  });
  const tray = page.getByRole('list', { name: 'Uploaded files' });
  await expect(tray.getByText('Read 40 of 42 pages · the rest are waiting')).toBeVisible({ timeout: 10000 });
  await tray.getByRole('button', { name: 'Continue reading' }).click();
  await expect.poll(() => reprocessed).toEqual({ pages: [41, 42] });
  void calls;
});
