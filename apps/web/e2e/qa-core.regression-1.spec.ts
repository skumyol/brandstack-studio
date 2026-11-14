import { test, expect, Page } from '@playwright/test';

const project = { id: 401, name: 'QA Hotel', project_type: 'hotel', market: 'Singapore', client_name: 'QA Client', operator_name: '', stage: 'strategy', status: 'active' };
const summary = { ...project, progress_pct: 0, completed_steps: 0, total_steps: 16, active_step: 'Project Intake', output_count: 0, message_count: 0, last_activity: null, org_id: null };
const stats = { total_projects: 1, total_outputs: 0, total_messages: 0, total_critiques: 0, projects_by_type: {hotel: 1}, projects: [summary] };

async function mockApp(page: Page) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/projects') body = [project];
    else if (path === '/projects/dashboard/stats') body = stats;
    else if (path === '/projects/401') body = project;
    else if (path === '/projects/401/brief') body = {content_markdown: '', content_json: '{}'};
    else if (path === '/projects/401/brief-fields') body = {project_type: 'hotel', fields: [{section: 'Project', fields: [{key:'project_name',label:'Project name',type:'text',placeholder:''}]}]};
    else if (path === '/projects/401/workflow') body = [{id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0}];
    else if (path === '/projects/401/chat/threads') body = [{id:1,project_id:401,workflow_step:'intake',title:'New Chat',is_archived:false,message_count:0}];
    else if (path === '/hermes/status') body = {enabled:false};
    else if (path === '/projects/401/next-step') body = {step_key:'intake',label:'Project Intake',suggestion:'Discuss the brief'};
    if (path.endsWith('/outputs/events')) {
      await route.fulfill({status:200,contentType:'text/event-stream',body:': connected\n\n'});
      return;
    }
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  });
}

test.beforeEach(async ({page}) => { await mockApp(page); });

// Regression: QA-004 — empty filters hid the controls needed to recover.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('empty category keeps filters available and allows returning to all projects', async ({page}) => {
  await page.goto('/projects',{waitUntil:'domcontentloaded'});
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
  await page.getByRole('combobox',{name:'Filter projects by type'}).selectOption('retail');
  await expect(page.getByText('No projects match this filter.')).toBeVisible();
  await page.getByRole('combobox',{name:'Filter projects by type'}).selectOption('all');
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
});

// Regression: QA-003 — failed optional statistics hid a successful project list.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('project cards remain usable when statistics fail', async ({page}, testInfo) => {
  await page.route('**/api/projects/dashboard/stats',route => route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Statistics unavailable"}'}));
  await page.goto('/projects',{waitUntil:'domcontentloaded'});
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
  await expect(page.getByText('No projects match this filter.')).toBeHidden();
  await expect(page.getByRole('combobox',{name:'Sort projects'})).toBeVisible();
  await page.screenshot({path:testInfo.outputPath('dashboard-stats-failure-after.png')});
  await page.getByRole('combobox',{name:'Filter projects by type'}).selectOption('retail');
  await page.getByRole('combobox',{name:'Filter projects by type'}).selectOption('all');
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
});

// Regression: QA-005 — project submission failures were unhandled and lost retry guidance.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
for (const failure of [
  {status:429, body:{detail:'Rate limit exceeded',retry_after:30}, expected:'Try again in 30 seconds.'},
  {status:422, body:{detail:[{loc:['body','name'],msg:'String should have at least 1 character'}]}, expected:'name: String should have at least 1 character'},
  {status:503, body:'<html>proxy error</html>', expected:'Request failed (503). Try again.'},
]) {
  test(`project creation reports ${failure.status} and preserves a retryable form`, async ({page}, testInfo) => {
    const errors: string[] = [];
    page.on('pageerror',err=>errors.push(err.message));
    let attempts = 0;
    await page.route('**/api/projects',async route=> {
      if (route.request().method() !== 'POST') return route.fallback();
      attempts++;
      await route.fulfill(attempts === 1
        ? {status:failure.status,contentType:typeof failure.body === 'string' ? 'text/html' : 'application/json',body:typeof failure.body === 'string' ? failure.body : JSON.stringify(failure.body)}
        : {status:200,contentType:'application/json',body:JSON.stringify(project)});
    });
    await page.goto('/projects',{waitUntil:'domcontentloaded'});
    await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
    await page.getByRole('button',{name:'+ New project',exact:true}).click();
    await page.getByLabel('Name',{exact:true}).fill('Retry Hotel');
    await page.getByRole('button',{name:'Create',exact:true}).click();
    await expect(page.getByRole('dialog', { name: 'New project', exact: true }).getByRole('alert')).toContainText(failure.expected);
    await expect(page.getByLabel('Name',{exact:true})).toHaveValue('Retry Hotel');
    await expect(page.getByRole('button',{name:'Create',exact:true})).toBeEnabled();
    if (failure.status === 429) await page.screenshot({path:testInfo.outputPath('create-failure-after.png')});
    await page.getByRole('button',{name:'Create',exact:true}).click();
    await expect(page).toHaveURL(/\/projects\/401$/);
    expect(attempts).toBe(2);
    expect(errors).toEqual([]);
  });
}

test('project creation blocks duplicate submissions while a request is pending', async ({page}) => {
  let release!: () => void;
  const pending = new Promise<void>(resolve=>{release=resolve;});
  let submissions=0;
  await page.route('**/api/projects',async route=>{
    if (route.request().method() !== 'POST') return route.fallback();
    submissions++;
    await pending;
    await route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Temporarily unavailable"}'});
  });
  await page.goto('/projects',{waitUntil:'domcontentloaded'});
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
  await page.getByRole('button',{name:'+ New project',exact:true}).click();
  await page.getByLabel('Name',{exact:true}).fill('Pending project');
  await page.getByRole('button',{name:'Create',exact:true}).click();
  await expect.poll(()=>submissions).toBe(1);
  await expect(page.getByRole('button',{name:'Creating…',exact:true})).toBeDisabled();
  await page.locator('form').evaluate(form=>form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true})));
  release();
  await expect(page.getByRole('dialog', { name: 'New project', exact: true }).getByRole('alert')).toContainText('Temporarily unavailable');
  expect(submissions).toBe(1);
});

test('a failed project list shows recovery instead of claiming the account is empty',async ({page})=>{
  await page.route('**/api/projects',route=>route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Projects unavailable"}'}));
  await page.goto('/projects',{waitUntil:'domcontentloaded'});
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Projects unavailable');
  await expect(page.getByText(/No projects yet/)).toBeHidden();
  await page.unroute('**/api/projects');
  await page.getByRole('button',{name:'Retry',exact:true}).click();
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
});

// Regression: QA-001 — edits made during a brief save were incorrectly marked saved.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
for (const mode of ['structured','markdown']) {
  test(`${mode} brief preserves edits made during a pending save`,async ({page}, testInfo)=>{
    let release!: () => void;
    const pending = new Promise<void>(resolve=>{release=resolve;});
    const submissions: any[]=[];
    await page.route('**/api/projects/401/brief',async route=>{
      if (route.request().method() !== 'PUT') return route.fallback();
      const submitted=route.request().postDataJSON();
      submissions.push(submitted);
      await pending;
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({content_markdown:submitted.content_markdown || '# First edit'})});
    });
    await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
    await page.getByRole('tab',{name:'Brief',exact:true}).click();
    if(mode === 'markdown') await page.getByRole('button',{name:'Markdown',exact:true}).click();
    const input=mode === 'structured' ? page.getByRole('textbox',{name:'Project name',exact:true}) : page.getByPlaceholder('# Project brief...',{exact:true});
    await input.fill('First edit');
    await page.getByRole('button',{name:'Save',exact:true}).click();
    await expect.poll(()=>submissions.length).toBe(1);
    await expect(page.getByRole('button',{name:'Saving…',exact:true})).toBeDisabled();
    await input.fill('Second edit while saving');
    release();
    await expect(page.getByRole('button',{name:'Save',exact:true})).toBeEnabled();
    await expect(page.getByText('unsaved',{exact:true})).toBeVisible();
    await expect(input).toHaveValue('Second edit while saving');
    await page.screenshot({path:testInfo.outputPath('brief-save-race-after.png')});
    const submittedText=mode === 'structured' ? submissions[0].content_json.fields.project_name : submissions[0].content_markdown;
    expect(submittedText).toBe('First edit');
    await page.getByRole('button',{name:'Save',exact:true}).click();
    await expect(page.getByRole('button',{name:'Saved',exact:true})).toBeDisabled();
    await expect(page.getByText('unsaved',{exact:true})).toBeHidden();
    expect(submissions).toHaveLength(2);
    expect(mode === 'structured' ? submissions[1].content_json.fields.project_name : submissions[1].content_markdown).toBe('Second edit while saving');
  });
}

test('failed brief saves retain editable text and allow retry',async ({page})=>{
  const errors: string[]=[];
  page.on('pageerror',err=>errors.push(err.message));
  let attempts=0;
  await page.route('**/api/projects/401/brief',async route=>{
    if (route.request().method() !== 'PUT') return route.fallback();
    attempts++;
    await route.fulfill({status:attempts === 1 ? 503 : 200,contentType:'application/json',body:attempts === 1 ? '{"detail":"Brief service unavailable"}' : '{"content_markdown":"# Preserved edit"}'});
  });
  await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'Brief',exact:true}).click();
  await page.getByRole('textbox',{name:'Project name',exact:true}).fill('Preserved edit');
  await page.getByRole('button',{name:'Save',exact:true}).click();
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Brief service unavailable');
  await expect(page.getByRole('textbox',{name:'Project name',exact:true})).toHaveValue('Preserved edit');
  await page.getByRole('button',{name:'Save',exact:true}).click();
  await expect(page.getByRole('button',{name:'Saved',exact:true})).toBeDisabled();
  expect(errors).toEqual([]);
});

test('AI brief refresh preserves manually cleared and edited fields',async ({page})=>{
  let refresh=false;
  await page.route('**/api/projects/401/brief',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({content_markdown:'# Original',content_json:{fields:{project_name:refresh ? 'AI update' : 'Original'}}})}));
  await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:'Brief',exact:true}).click();
  await page.getByRole('textbox',{name:'Project name',exact:true}).fill('');
  refresh=true;
  const response=page.waitForResponse('**/api/projects/401/brief');
  await page.evaluate(()=>window.dispatchEvent(new Event('brief_updated')));
  await response;
  await expect(page.getByText('auto-filled from chat',{exact:true})).toBeVisible();
  await expect(page.getByRole('textbox',{name:'Project name',exact:true})).toHaveValue('');
  await expect(page.getByText('unsaved',{exact:true})).toBeVisible();
});

// Regression: QA-002 — missing projects displayed Loading forever, without recovery.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
for (const status of [404,503]) {
  test(`workspace displays a useful ${status} failure and can retry`,async ({page})=>{
    let recovered=false;
    await page.route('**/api/projects/401',route=>recovered ? route.fallback() : route.fulfill({status,contentType:'application/json',body:JSON.stringify({detail:status === 404 ? 'Project not found' : 'Project service unavailable'})}));
    await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
    await expect(page.getByRole('heading',{name:'Unable to open project'})).toBeVisible();
    await expect(page.getByRole('main').getByRole('alert')).toContainText(status === 404 ? 'Project not found' : 'Project service unavailable');
    await expect(page.getByRole('link',{name:'Back to projects'})).toHaveAttribute('href','/projects');
    recovered=true;
    await page.getByRole('button',{name:'Retry',exact:true}).click();
    await expect(page.getByRole('heading',{name:'QA Hotel'})).toBeVisible();
    await expect(page.getByRole('heading',{name:'Unable to open project'})).toBeHidden();
  });
}

test('invalid workspace IDs explain the bad link without sending invalid API requests',async ({page})=>{
  let invalidRequests=0;
  page.on('request',request=>{if(request.url().includes('/api/projects/not-a-project')) invalidRequests++;});
  await page.goto('/projects/not-a-project',{waitUntil:'domcontentloaded'});
  await expect(page.getByRole('main').getByRole('alert')).toContainText('This project link is invalid.');
  expect(invalidRequests).toBe(0);
});

test('an expired workspace session returns to login',async ({page})=>{
  await page.route('**/api/projects/401',route=>route.fulfill({status:401,contentType:'application/json',body:'{"detail":"Not authenticated"}'}));
  await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('heading',{name:'Log in',exact:true})).toBeVisible();
});

test('slow optional statistics do not delay usable project cards',async ({page})=>{
  let release!: () => void;
  const pending=new Promise<void>(resolve=>{release=resolve;});
  await page.route('**/api/projects/dashboard/stats',async route=>{
    await pending;
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(stats)});
  });
  await page.goto('/projects',{waitUntil:'domcontentloaded'});
  await expect(page.getByRole('link',{name:/QA Hotel/})).toBeVisible();
  await expect(page.getByRole('status')).toBeHidden();
  release();
  await expect(page.getByRole('link',{name:/QA Hotel/})).toContainText('0/16');
});

// Regression: QA-006 — opening Brainstorm also loaded and created hidden workflow chats.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('workflow chat initializes on first visit and switching tabs preserves brainstorm drafts',async ({page}, testInfo)=>{
  const threadRequests: string[]=[];
  page.on('request',request=>{if(new URL(request.url()).pathname.endsWith('/chat/threads')) threadRequests.push(request.url());});
  const brainstormLoaded=page.waitForResponse(response=>new URL(response.url()).pathname === '/api/projects/401/chat/messages');
  await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
  await brainstormLoaded;
  await expect(page.getByRole('tab',{name:'Brief',exact:true})).toBeVisible();
  expect(threadRequests).toHaveLength(0);
  await page.getByRole('textbox',{name:'Brainstorm message'}).fill('Keep this brainstorm draft');
  await page.getByRole('button',{name:'Chat',exact:true}).click();
  await expect(page.getByRole('button',{name:'Chat history',exact:true})).toBeVisible();
  expect(threadRequests.length).toBeGreaterThan(0);
  await page.getByRole('button',{name:'Brainstorm',exact:true}).click();
  await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toHaveValue('Keep this brainstorm draft');
  await page.screenshot({path:testInfo.outputPath('hidden-chat-after.png')});
});
