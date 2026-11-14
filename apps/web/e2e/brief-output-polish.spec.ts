import { test, expect, Page } from '@playwright/test';

async function mockWorkspace(page: Page, opts: { versions?: unknown[]; outputs?: unknown[]; briefFields?: unknown; generated?: Record<string, string> } = {}) {
  const project = { id: 401, name: 'QA Hotel', project_type: 'hotel', market: 'Singapore', client_name: 'QA', stage: 'strategy', status: 'active' };
  const outputs = opts.outputs ?? [{ id: 501, project_id: 401, title: 'Positioning draft', output_type: 'positioning', content_markdown: 'Original output content', status: 'draft', version: 1, agent_id: 'brand_strategist', model_id: 'mock' }];
  const briefFields = opts.briefFields ?? { fields: [{ section: 'Core', fields: [{ key: 'name', label: 'Project name', type: 'text', placeholder: 'Name' }, { key: 'market', label: 'Market', type: 'text', placeholder: 'Market' }] }], project_type: 'hotel' };
  const generated = opts.generated ?? { market: 'Singapore luxury' };
  let restoredWith: number | null = null;
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev', name: 'QA' };
    else if (path === '/projects/401') body = project;
    else if (path === '/projects/401/outputs') body = outputs;
    else if (path === '/projects/401/workflow') body = [{ id: 1, step_key: 'intake', label: 'Project Intake', status: 'active', order_index: 0 }];
    else if (path === '/projects/401/brief' && method === 'GET') body = { content_markdown: '', content_json: '{"fields":{"name":"Morrow House"}}', version: 2 };
    else if (path === '/projects/401/brief' && method === 'PUT') body = { content_markdown: 'ok' };
    else if (path === '/projects/401/brief-fields') body = briefFields;
    else if (path === '/projects/401/brief/versions') body = opts.versions ?? [];
    else if (/^\/projects\/401\/brief\/versions\/\d+\/restore$/.test(path) && method === 'POST') {
      restoredWith = Number(path.split('/').slice(-2)[0]);
      body = { content_markdown: '# old brief', content_json: '{"fields":{"name":"Restored Hotel"}}', version: 3 };
    }
    else if (path === '/projects/401/brief/generate' && method === 'POST') body = { fields: { name: 'Morrow House', market: generated.market }, generated };
    else if (path === '/projects/401/outputs/events') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: ': connected\n\n' });
    else if (path === '/projects/401/feedback') body = [];
    else if (path === '/projects/401/source-materials') body = [];
    else if (path === '/projects/401/next-step') body = { step_key: 'intake', label: 'Intake', suggestion: 's', suggestions: [], context: { has_brief: true, outputs_for_step: 0, chats_for_step: 0, next_step: null } };
    else if (path === '/projects/401/chat/threads') body = [{ id: 9, project_id: 401, workflow_step: 'intake', title: 'Chat', is_archived: false, message_count: 0, created_at: '', updated_at: '' }];
    else if (path === '/projects/401/chat/messages') body = [];
    else if (/^\/outputs\/501\/versions$/.test(path)) body = [];
    else if (/^\/outputs\/501\/approvals$/.test(path)) body = [];
    else if (path === '/models') body = [];
    else if (path === '/hermes/status') body = { enabled: false, mode: 'off', streaming_mode: 'off' };
    else if (path === '/provider-keys') body = [{ id: 1, provider: 'openai', is_default: true }];
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
  return { getRestored: () => restoredWith };
}

test('brief history lists versions and restore repopulates the form', async ({ page }) => {
  const versions = [
    { id: 31, brief_id: 5, version: 2, content_markdown: '# v2', content_json: '{}', source: 'manual', created_at: '2026-10-30T10:00:00Z' },
    { id: 30, brief_id: 5, version: 1, content_markdown: '# v1', content_json: '{}', source: 'auto_extract', created_at: '2026-10-29T10:00:00Z' },
  ];
  const m = await mockWorkspace(page, { versions });
  await page.goto('/projects/401');
  await page.getByRole('tab', { name: 'Brief', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Draft from chats' })).toBeVisible();
  await page.getByRole('button', { name: 'History' }).first().click();
  await expect(page.getByText('v2')).toBeVisible();
  await expect(page.getByText('Auto', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Restore' }).first().click();
  await expect(page.getByRole('textbox', { name: 'Project name' })).toHaveValue('Restored Hotel');
  expect(m.getRestored()).toBe(2);
  await page.getByRole('button', { name: 'History' }).first().click();
  await expect(page.getByText('v2')).not.toBeVisible();
});

test('brief history shows empty state', async ({ page }) => {
  await mockWorkspace(page, { versions: [] });
  await page.goto('/projects/401');
  await page.getByRole('tab', { name: 'Brief', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Draft from chats' })).toBeVisible();
  await page.getByRole('button', { name: 'History' }).first().click();
  await expect(page.getByText('No earlier versions.')).toBeVisible();
});

test('draft from conversations fills only untouched fields', async ({ page }) => {
  await mockWorkspace(page, { generated: { market: 'AI market', name: 'AI name' } });
  await page.goto('/projects/401');
  await page.getByRole('tab', { name: 'Brief', exact: true }).click();
  const name = page.getByRole('textbox', { name: 'Project name' });
  await name.fill('My own name');
  await page.getByRole('button', { name: 'Draft from chats' }).click();
  await expect(name).toHaveValue('My own name');
  await expect(page.getByRole('textbox', { name: 'Market' })).toHaveValue('AI market');
  await expect(page.getByText(/AI filled 1 field/)).toBeVisible();
});

test('output history and approvals show empty states and toggle closed', async ({ page }) => {
  await mockWorkspace(page);
  await page.goto('/projects/401');
  await page.getByRole('tab', { name: /Outputs/ }).click();
  await expect(page.getByRole('combobox', { name: 'Status for Positioning draft' })).toBeVisible();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await expect(page.getByText('No earlier versions. Saved revisions will appear here.')).toBeVisible();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await expect(page.getByText('No earlier versions. Saved revisions will appear here.')).not.toBeVisible();
  await page.getByRole('button', { name: 'Approvals' }).click();
  await expect(page.getByText('No reviews yet.')).toBeVisible();
  await page.getByRole('button', { name: 'Approvals' }).click();
  await expect(page.getByText('No reviews yet.')).not.toBeVisible();
});

test('an output opens as a readable document and Escape returns focus to its title', async ({page}) => {
  await mockWorkspace(page);
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  const title = page.getByRole('button',{name:'Positioning draft',exact:true});
  await title.click();
  const document = page.getByRole('dialog',{name:'Positioning draft'});
  await expect(document.getByText('Original output content',{exact:true})).toBeVisible();
  await expect(document).toContainText('Version 1');
  await page.keyboard.press('Escape');
  await expect(document).toBeHidden();
  await expect(title).toBeFocused();
});

test('mobile workflow closes with Escape and returns focus to its trigger', async ({page}) => {
  await mockWorkspace(page);
  await page.setViewportSize({width:375,height:812});
  await page.goto('/projects/401');
  const trigger = page.getByRole('button',{name:'Workflow',exact:true});
  await trigger.click();
  const workflow = page.getByRole('dialog',{name:'Project workflow'});
  await expect(workflow.getByRole('button',{name:'Complete step',exact:true})).toBeInViewport();
  await page.keyboard.press('Escape');
  await expect(workflow).toBeHidden();
  await expect(trigger).toBeFocused();
});
