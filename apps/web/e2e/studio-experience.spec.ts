import { test, expect, Page } from '@playwright/test';

const project = { id: 401, name: 'Morrow House', project_type: 'hotel', market: 'Singapore', client_name: 'Morrow Hospitality', operator_name: '', stage: 'strategy', status: 'active' };
async function mockStudio(page: Page) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/projects') body = [project];
    if (path === '/projects/dashboard/stats') body = { total_outputs: 2, total_messages: 5, total_critiques: 1, projects: [] };
    if (path === '/projects/401') body = project;
    if (path === '/projects/401/brief') body = {content_markdown:'',content_json:'{}'};
    if (path === '/projects/401/brief-fields') body = {fields:[]};
    if (path === '/projects/401/workflow') body = Array.from({length:16}, (_,i) => ({id:i+1,step_key:i ? `step_${i}` : 'intake',label:i ? `Brand development step ${i+1}` : 'Project Intake',status:i ? 'blocked' : 'active',order_index:i}));
    if (path === '/projects/401/chat/threads') body = [{id:1,title:'Strategy',message_count:0}];
    if (path === '/projects/401/next-step') body = {step_key:'intake',label:'Project Intake',suggestion:'Discuss the brief'};
    if (path.endsWith('/events')) return route.fulfill({contentType:'text/event-stream',body:': connected\n\n'});
    await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
  });
}
test.beforeEach(async ({page}) => { await mockStudio(page); });

test('long conversations retry earlier history and prepend it once in reading order',async({page})=>{
 const messages=Array.from({length:65},(_,index)=>({id:index+1,role:'assistant',content:`Conversation entry ${String(index+1).padStart(2,'0')}. A considered brand direction.`,provider:'deepseek'}));
 let earlierCalls=0,release:()=>void=()=>{};const gate=new Promise<void>(resolve=>{release=resolve;});
 await page.route('**/api/projects/401/chat/messages?**',async route=>{
  const params=new URL(route.request().url()).searchParams;
  if(!params.has('offset'))return route.fulfill({contentType:'application/json',body:JSON.stringify(messages.slice(15))});
  earlierCalls++;
  if(earlierCalls===1)return route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Earlier history unavailable. Try again."}'});
  await gate;return route.fulfill({contentType:'application/json',body:JSON.stringify(messages.slice(0,15))});
 });
 await page.goto('/projects/401');await page.getByRole('button',{name:'Chat',exact:true}).click();
 const latest=page.getByText(messages[64].content,{exact:true});await expect(latest).toBeVisible();
 await expect(page.getByText(messages[0].content,{exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'Load earlier messages',exact:true}).click();await expect(page.getByRole('main').getByRole('alert')).toContainText('Earlier history unavailable');
 await page.getByRole('button',{name:'Load earlier messages',exact:true}).click();await expect(page.getByRole('button',{name:'Loading history…',exact:true})).toBeDisabled();expect(earlierCalls).toBe(2);
 const anchor=page.getByText(messages[15].content,{exact:true});const before=await anchor.boundingBox();release();
 await expect(page.getByText(messages[0].content,{exact:true})).toHaveCount(1);await expect(page.getByRole('button',{name:'Load earlier messages',exact:true})).toBeHidden();
 await expect.poll(async()=>Math.abs((await anchor.boundingBox())!.y-before!.y)).toBeLessThan(80);
 const entries=await page.locator('p').allTextContents();
 const conversation=entries.filter(value=>value.startsWith('Conversation entry'));
 expect(conversation).toEqual(messages.map(message=>message.content));expect(earlierCalls).toBe(2);
});

test('project search matches client and market and recovers from no results', async ({page}) => {
  await page.goto('/projects');
  const projectLink = page.getByRole('link',{name:/Morrow House/});
  await expect(projectLink).toBeVisible();
  await page.getByRole('searchbox',{name:'Search projects'}).fill('Singapore');
  await expect(projectLink).toBeVisible();
  await page.getByRole('searchbox',{name:'Search projects'}).fill('No such studio');
  await expect(projectLink).toBeHidden();
  await page.getByRole('button',{name:'Clear filters'}).click();
  await expect(projectLink).toBeVisible();
  await expect(page.getByRole('searchbox')).toBeFocused();
});

for (const width of [375,768,1440]) {
  test(`workspace panels and actions remain reachable at ${width}px`, async ({page}) => {
    await page.setViewportSize({width,height:900});
    await page.goto('/projects/401');
    await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.getByRole('button',{name:'What makes this brand worth choosing?'}).click();
    await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toHaveValue('What makes this brand worth choosing?');
    if (width < 1024) await page.getByRole('button',{name:'Workflow',exact:true}).click();
    await expect(page.getByRole('button',{name:'Complete step'})).toBeInViewport();
    const list = page.getByRole('complementary',{name:'Project workflow'}).locator('.workspace-scroll');
    await list.evaluate(el => { el.scrollTop = el.scrollHeight; });
    await expect(page.getByRole('button',{name:/16 Brand development/})).toBeInViewport();
    if (width < 1024) await page.keyboard.press('Escape');
    await page.getByRole('tab',{name:'Sources',exact:true}).click();
    await expect(page.getByRole('button',{name:'Upload source'})).toBeInViewport();
  });
}

for (const mode of ['brainstorm','chat']) {
  test(`${mode} renders events divided across network chunks`, async ({page}) => {
    await page.goto('/projects/401');
    await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toBeVisible();
    if (mode === 'chat') await page.getByRole('button',{name:'Chat',exact:true}).click();
    await page.evaluate(() => {
      const originalFetch = window.fetch;
      window.fetch = async (input, init) => {
        if (String(input).endsWith('/stream')) {
          const encoder = new TextEncoder();
          return new Response(new ReadableStream({start(controller) {
            const chunks = ['event: chunk\n','data: {"text":"An early brand idea"}\n\n','event: done\n','data: {"full_response":"A final brand strategy"}\n\n'];
            chunks.forEach((chunk,i) => setTimeout(() => {controller.enqueue(encoder.encode(chunk)); if(i === chunks.length-1) controller.close();}, i * 350));
          }}),{headers:{'Content-Type':'text/event-stream'}});
        }
        return originalFetch(input,init);
      };
    });
    await page.getByRole('textbox',{name:mode === 'chat' ? 'Chat message' : 'Brainstorm message'}).fill('Explore a new territory');
    await page.getByRole('button',{name:'Send',exact:true}).click();
    await expect(page.getByText('An early brand idea',{exact:true})).toBeVisible();
    await expect(page.getByText('A final brand strategy',{exact:true})).toBeVisible();
    await expect(page.getByRole('button',{name:'Stop',exact:true})).toBeHidden();
  });
}

test('Stop cancels a brainstorm while waiting for response headers', async ({page}) => {
  await page.goto('/projects/401');
  await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toBeVisible();
  await page.evaluate(() => {
    const originalFetch = window.fetch;
    window.fetch = async (input,init) => {
      if (String(input).endsWith('/stream')) return new Promise<Response>((_resolve,reject) => {
        init?.signal?.addEventListener('abort',() => {
          document.documentElement.dataset.streamAborted = 'true';
          reject(new DOMException('Stopped','AbortError'));
        });
      });
      return originalFetch(input,init);
    };
  });
  await page.getByRole('textbox',{name:'Brainstorm message'}).fill('Think about this');
  await page.getByRole('button',{name:'Send',exact:true}).click();
  await page.getByRole('button',{name:'Stop',exact:true}).click();
  await expect.poll(() => page.evaluate(() => document.documentElement.dataset.streamAborted)).toBe('true');
  await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toBeEnabled();
});

test('a new studio can create an organization and configure its branding', async ({page}) => {
  let submitted: unknown;
  await page.route('**/api/organizations', async route => {
    if (route.request().method() !== 'POST') return route.fallback();
    submitted = route.request().postDataJSON();
    await route.fulfill({contentType:'application/json',body:JSON.stringify({id:12,name:'Fieldwork Studio',slug:'fieldwork-studio',primary_color:'#112233',secondary_color:'#fafafa'})});
  });
  await page.goto('/settings');
  await page.getByRole('button',{name:'Create an organization',exact:true}).click();
  await page.getByLabel('Studio name',{exact:true}).fill('Fieldwork Studio');
  await page.getByLabel('Studio handle (optional)').fill('fieldwork-studio');
  await page.getByRole('button',{name:'Create organization',exact:true}).click();
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('12');
  await expect(page.getByLabel('Primary color')).toHaveValue('#112233');
  expect(submitted).toEqual({name:'Fieldwork Studio',slug:'fieldwork-studio'});
});

test('model picker fits the mobile viewport, retries an empty catalog, and restores focus', async ({page}) => {
  await page.setViewportSize({width:375,height:812});
  let attempts = 0;
  await page.route('**/api/models/openrouter', async route => {
    attempts++;
    await route.fulfill(attempts === 1 ? {status:503,contentType:'application/json',body:'{"detail":"Catalog unavailable"}'} : {contentType:'application/json',body:'[]'});
  });
  await page.goto('/projects/401');
  await page.getByRole('button',{name:'AI options',exact:true}).click();
  const trigger = page.getByRole('button',{name:'Auto',exact:true});
  await trigger.click();
  const picker = page.getByRole('dialog',{name:'Choose an AI model'});
  await expect(picker).toBeVisible();
  await expect(page.getByRole('combobox',{name:'Search models',exact:true})).toBeFocused();
  const bounds = await picker.boundingBox();
  expect(bounds!.x).toBeGreaterThanOrEqual(0);
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(375);
  await picker.getByRole('button',{name:'Retry',exact:true}).click();
  await expect(picker.getByText('No models are available in the catalog.')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(picker).toBeHidden();
  await expect(trigger).toBeFocused();
  expect(attempts).toBe(2);
});

test('existing projects open at the active workflow step rather than completed intake', async ({page}) => {
  await page.route('**/api/projects/401/workflow', route => route.fulfill({contentType:'application/json',body:JSON.stringify([
    {id:1,step_key:'intake',label:'Project Intake',status:'completed',order_index:0},
    {id:2,step_key:'positioning',label:'Positioning Routes',status:'active',order_index:1},
  ])}));
  await page.goto('/projects/401');
  const step = page.getByRole('button',{name:'02 Positioning Routes Active'});
  await expect(step).toHaveAttribute('aria-current','step');
  // Workflow-first: a project under way opens on the step chat, not brainstorm.
  await expect(page.getByRole('textbox',{name:'Chat message'})).toBeVisible();
});

test('deck preview exposes failures and protects local edits when closing', async ({page}) => {
  let attempts = 0;
  await page.route('**/api/projects/401/exports/deck-json', async route => {
    attempts++;
    await route.fulfill(attempts === 1 ? {status:503,contentType:'application/json',body:'{"detail":"Deck temporarily unavailable"}'} : {contentType:'application/json',body:JSON.stringify({slides:[{slide_type:'title',title:'Brand direction'}]})});
  });
  await page.goto('/projects/401');
  await page.getByRole('button',{name:'Preview deck',exact:true}).click();
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Deck temporarily unavailable');
  await page.getByRole('button',{name:'Preview deck',exact:true}).click();
  const dialog = page.getByRole('dialog',{name:'Deck preview',exact:true});
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button',{name:'Edit',exact:true}).click();
  await dialog.getByRole('textbox').fill('A more distinctive direction');
  await page.keyboard.press('Escape');
  await expect(dialog.getByText('Download JSON to keep your edits before closing.')).toBeVisible();
  await dialog.getByRole('button',{name:'Keep editing'}).click();
  await expect(dialog.getByRole('textbox')).toHaveValue('A more distinctive direction');
  await page.keyboard.press('Escape');
  await dialog.getByRole('button',{name:'Discard edits'}).click();
  await expect(dialog).toBeHidden();
});

test('completed-step review loads a conversation when expanded', async ({page}) => {
  await page.route('**/api/projects/401/workflow', route => route.fulfill({contentType:'application/json',body:JSON.stringify([{id:1,step_key:'intake',label:'Project Intake',status:'completed',order_index:0}])}));
  await page.route('**/api/projects/401/chat/messages?thread_id=1', route => route.fulfill({contentType:'application/json',body:JSON.stringify([{id:1,role:'assistant',content:'The story begins with the neighbourhood.'}])}));
  await page.goto('/projects/401');
  await expect(page.getByText('Conversation history (1 chat)')).toBeVisible();
  await expect(page.getByText('No messages in this chat.')).toBeHidden();
  await page.getByRole('button',{name:/Strategy 0 messages/}).click();
  await expect(page.getByText('The story begins with the neighbourhood.')).toBeVisible();
});

for (const mode of ['brainstorm','chat']) {
  test(`${mode} keeps attachments and text after a failed send and retries the same files`, async ({page}) => {
    let attempts=0;
    const payloads: any[]=[];
    await page.route('**/api/projects/401/chat/multimodal/stream', async route => {
      payloads.push(route.request().postDataJSON());
      await route.fulfill(++attempts===1
        ? {status:503,contentType:'application/json',body:'{"detail":"Provider temporarily unavailable"}'}
        : {contentType:'text/event-stream',body:'event: done\ndata: {"full_response":"A direction from your reference"}\n\n'});
    });
    await page.goto('/projects/401');
    if(mode==='chat')await page.getByRole('button',{name:'Chat',exact:true}).click();
    const composer=page.getByRole('textbox',{name:mode==='chat'?'Chat message':'Brainstorm message'});
    const panel=composer.locator('xpath=ancestor::section[1]');
    await panel.locator('input[type=file]').first().setInputFiles({name:'studio-notes.txt',mimeType:'text/plain',buffer:Buffer.from('Keep the neighbourhood distinctive')});
    await expect(panel.getByRole('button',{name:'Remove studio-notes.txt'})).toBeVisible();
    await composer.fill('Find a territory in this reference');
    await panel.getByRole('button',{name:'Send',exact:true}).click();
    await expect(panel.getByRole('alert')).toContainText('Provider temporarily unavailable');
    await expect(composer).toHaveValue('Find a territory in this reference');
    await expect(panel.getByRole('button',{name:'Remove studio-notes.txt'})).toBeVisible();
    await panel.getByRole('button',{name:'Send',exact:true}).click();
    await expect(panel.getByText('A direction from your reference',{exact:true})).toBeVisible();
    await expect(panel.getByRole('button',{name:'Remove studio-notes.txt'})).toBeHidden();
    expect(payloads[1].attachments).toEqual(payloads[0].attachments);
    expect(payloads[1].message).toBe(payloads[0].message);
  });
}

test('a late workflow thread response cannot replace the selected step conversation',async({page})=>{
  await page.setViewportSize({width:1440,height:900});
  let release:()=>void=()=>{};const gate=new Promise<void>(resolve=>{release=resolve;});
  let started=false;
  await page.route('**/api/projects/401/workflow',route=>route.fulfill({contentType:'application/json',body:JSON.stringify([
    {id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0},
    {id:2,step_key:'positioning',label:'Positioning Routes',status:'not_started',order_index:1}
  ])}));
  await page.route('**/api/projects/401/chat/threads?*',async route=>{
    if(new URL(route.request().url()).searchParams.get('workflow_step')==='intake'){
      started=true;await gate;
      return route.fulfill({contentType:'application/json',body:'[{"id":101,"title":"Old intake","message_count":1}]'});
    }
    await route.fulfill({contentType:'application/json',body:'[{"id":102,"title":"Current positioning","message_count":1}]'});
  });
  await page.route('**/api/projects/401/chat/messages?*',route=>route.fulfill({contentType:'application/json',body:JSON.stringify([{role:'assistant',content:route.request().url().includes('thread_id=102')?'Positioning history':'Outdated intake history'}])}));
  await page.goto('/projects/401');await page.getByRole('button',{name:'Chat',exact:true}).click();
  await expect.poll(()=>started).toBe(true);
  await page.getByRole('button',{name:'02 Positioning Routes Ready'}).click();
  await expect(page.getByText('Positioning history',{exact:true})).toBeVisible();
  const oldResponse=page.waitForResponse(response=>response.url().includes('workflow_step=intake'));
  release();await oldResponse;
  await expect(page.getByText('Positioning history',{exact:true})).toBeVisible();
  await expect(page.getByText('Outdated intake history',{exact:true})).toBeHidden();
});

test('failed conversation history can be retried before sending a new message',async({page})=>{
  let failed=true;
  await page.route('**/api/projects/401/chat/messages?*',route=>route.fulfill(failed
    ?{status:503,contentType:'application/json',body:'{"detail":"History temporarily unavailable"}'}
    :{contentType:'application/json',body:'[{"role":"assistant","content":"Recovered strategy"}]'}));
  await page.goto('/projects/401');await page.getByRole('button',{name:'Chat',exact:true}).click();
  await expect(page.getByRole('main').getByRole('alert')).toContainText('History temporarily unavailable');
  await page.getByRole('textbox',{name:'Chat message'}).fill('Continue this direction');
  await expect(page.getByRole('button',{name:'Send',exact:true})).toBeDisabled();
  failed=false;await page.getByRole('button',{name:'Retry history'}).click();
  await expect(page.getByText('Recovered strategy',{exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Send',exact:true})).toBeEnabled();
});

test('workflow supports keyboard reordering, failure recovery, and confirmed removal',async({page})=>{
  await page.setViewportSize({width:1440,height:1000});
  let workflow=[
    {id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0},
    {id:2,step_key:'positioning',label:'Positioning Routes',status:'not_started',order_index:1},
    {id:3,step_key:'pillars',label:'Brand Pillars',status:'not_started',order_index:2}
  ];
  let reorderCalls=0,deletes=0;
  await page.route('**/api/projects/401/workflow',route=>route.fulfill({contentType:'application/json',body:JSON.stringify(workflow)}));
  await page.route('**/api/projects/401/workflow/reorder',async route=>{
    if(++reorderCalls===1)return route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Please retry"}'});
    const keys=route.request().postDataJSON().step_keys as string[];
    workflow=keys.map((key,index)=>({...workflow.find(step=>step.step_key===key)!,order_index:index}));
    await route.fulfill({contentType:'application/json',body:JSON.stringify(workflow)});
  });
  await page.route('**/api/projects/401/workflow/positioning',route=>{
    deletes++;workflow=workflow.filter(step=>step.step_key!=='positioning');return route.fulfill({json:workflow});
  });
  await page.goto('/projects/401');const sidebar=page.getByRole('complementary',{name:'Project workflow'});
  await sidebar.getByRole('button',{name:'Edit workflow',exact:true}).click();
  const editor=page.getByRole('dialog',{name:'Edit workflow',exact:true});
  const reorder=async()=>{
    await editor.getByRole('button',{name:'Reorder Positioning Routes',exact:true}).focus();
    await page.keyboard.press('Space',{delay:100});await expect(editor.getByRole('button',{name:'Reorder Positioning Routes',exact:true})).toHaveAttribute('aria-pressed','true');
    await page.keyboard.press('ArrowDown');await expect(editor.getByRole('status').filter({hasText:'pillars'})).toBeVisible();
    await page.keyboard.press('Space');
  };
  await reorder();await expect(editor.getByRole('alert')).toContainText('Could not reorder steps');
  await expect(editor.locator('[data-step-key]').nth(1)).toContainText('Positioning Routes');
  await reorder();await expect(editor.locator('[data-step-key]').nth(2)).toContainText('Positioning Routes');
  await editor.getByRole('button',{name:'Remove Positioning Routes',exact:true}).click();expect(deletes).toBe(0);
  await editor.getByRole('button',{name:'Cancel',exact:true}).click();expect(deletes).toBe(0);
  await editor.getByRole('button',{name:'Remove Positioning Routes',exact:true}).click();
  await editor.getByRole('button',{name:'Remove step',exact:true}).click();
  await expect(editor.getByRole('button',{name:'Reorder Positioning Routes',exact:true})).toBeHidden();expect(deletes).toBe(1);
});

test('clearing a brainstorm requires confirmation and preserves it after a failed deletion',async({page})=>{
  let deletions=0;
  await page.route('**/api/projects/401/chat/brainstorm/stream',route=>route.fulfill({contentType:'text/event-stream',body:'event: done\ndata: {"full_response":"A useful direction to keep"}\n\n'}));
  await page.route('**/api/projects/401/chat/brainstorm/messages',route=>route.fulfill(++deletions===1?{status:503,contentType:'application/json',body:'{"detail":"Please retry"}'}:{contentType:'application/json',body:'{"ok":true}'}));
  await page.goto('/projects/401');await page.getByRole('textbox',{name:'Brainstorm message'}).fill('Explore a territory');
  await page.getByRole('button',{name:'Send',exact:true}).click();await expect(page.getByText('A useful direction to keep',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Clear',exact:true}).click();expect(deletions).toBe(0);
  await page.getByRole('button',{name:'Keep conversation',exact:true}).click();expect(deletions).toBe(0);
  await page.getByRole('button',{name:'Clear',exact:true}).click();await page.getByRole('button',{name:'Clear brainstorm',exact:true}).click();
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Could not clear');
  await expect(page.getByText('A useful direction to keep',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Clear brainstorm',exact:true}).click();
  await expect(page.getByText('A useful direction to keep',{exact:true})).toBeHidden();expect(deletions).toBe(2);
});

for(const mode of ['brainstorm','chat'])test(`${mode} clearly labels sample responses and keeps provider setup in a new tab`,async({page})=>{
 await page.goto('/projects/401');if(mode==='chat')await page.getByRole('button',{name:'Chat',exact:true}).click();
 const composer=page.getByRole('textbox',{name:mode==='chat'?'Chat message':'Brainstorm message'});const panel=composer.locator('xpath=ancestor::section[1]');
 await expect(panel.getByText('Preview mode.',{exact:true})).toBeVisible();
 await expect(panel.getByRole('link',{name:/Connect a provider/})).toHaveAttribute('target','_blank');
 await page.route('**/api/projects/401/chat/**/stream',route=>route.fulfill({contentType:'text/event-stream',body:'event: metadata\ndata: {"provider":"mock","model":"mock-brandstack"}\n\nevent: done\ndata: {"full_response":"A clearly identified sample direction"}\n\n'}));
 await page.route('**/api/projects/401/chat/stream',route=>route.fulfill({contentType:'text/event-stream',body:'event: metadata\ndata: {"provider":"mock","model":"mock-brandstack"}\n\nevent: done\ndata: {"full_response":"A clearly identified sample direction"}\n\n'}));
 await composer.fill('Explore a direction');await panel.getByRole('button',{name:'Send',exact:true}).click();
 await expect(panel.getByText('A clearly identified sample direction',{exact:true})).toBeVisible();
 await expect(panel.getByText('Preview response',{exact:true})).toBeVisible();
});

test('provider connection check failures can recover without claiming preview mode',async({page})=>{
 let failed=true;await page.route('**/api/provider-keys',route=>failed?route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Unavailable"}'}):route.fallback());
 await page.goto('/projects/401');await expect(page.getByText('Could not check your AI connection.',{exact:false})).toBeVisible();
 await expect(page.getByText('Preview mode.',{exact:true})).toBeHidden();failed=false;
 await page.getByRole('button',{name:'Retry connection check',exact:true}).click();await expect(page.getByText('Preview mode.',{exact:true})).toBeVisible();
});

test('returning after provider setup updates the connection state and keeps the composer draft',async({page})=>{
 let configured=false;await page.route('**/api/provider-keys',route=>route.fulfill({contentType:'application/json',body:JSON.stringify(configured?[{provider:'deepseek'}]:[])}));
 await page.goto('/projects/401');await expect(page.getByText('Preview mode.',{exact:true})).toBeVisible();
 const composer=page.getByRole('textbox',{name:'Brainstorm message'});await composer.fill('Keep this thought while I connect a provider.');
 configured=true;await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
 await expect(page.getByText('Preview mode.',{exact:true})).toBeHidden();await expect(composer).toHaveValue('Keep this thought while I connect a provider.');
});

for(const name of ['Share review','Preview deck'])test(`${name} returns focus to its opener after Escape`,async({page})=>{
 await page.route('**/api/projects/401/exports/deck-json',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({document_type:'brand_strategy_deck',slides:[{type:'cover',title:'Morrow House'}]})}));
 await page.goto('/projects/401');const opener=page.getByRole('button',{name,exact:true});await opener.click();
 await expect(page.getByRole('dialog')).toBeVisible();await page.keyboard.press('Escape');
 await expect(page.getByRole('dialog')).toBeHidden();await expect(opener).toBeFocused();
});

for (const mode of ['brainstorm', 'chat']) test(`${mode} stays cancellable across project views without starting a second request`, async ({page}) => {
  await page.goto('/projects/401');
  if (mode === 'chat') await page.getByRole('button',{name:'Chat',exact:true}).click();
  await page.evaluate(() => {
    const original = window.fetch;
    window.fetch = async (input, init) => {
      if (String(input).endsWith('/stream')) {
        document.documentElement.dataset.streamRequests = String(Number(document.documentElement.dataset.streamRequests || 0) + 1);
        return new Promise<Response>((_resolve, reject) => init?.signal?.addEventListener('abort', () => {
          document.documentElement.dataset.redesignAborted = 'true';
          reject(new DOMException('Stopped', 'AbortError'));
        }));
      }
      return original(input, init);
    };
  });
  const composer = page.getByRole('textbox',{name: mode === 'chat' ? 'Chat message' : 'Brainstorm message'});
  await composer.fill('Keep this response running while I read the brief.');
  await page.getByRole('button',{name:'Send',exact:true}).click();
  await page.getByRole('tab',{name:'Brief',exact:true}).click();
  await expect(page.getByRole('button',{name:/response in progress/})).toBeVisible();
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button',{name:'Stop',exact:true}).click();
  await expect.poll(() => page.evaluate(() => document.documentElement.dataset.redesignAborted)).toBe('true');
  expect(await page.evaluate(() => document.documentElement.dataset.streamRequests)).toBe('1');
  await page.getByRole('tab',{name:'Work',exact:true}).click();
  await expect(composer).toBeEnabled();
});

test('AI model selection supports search and keyboard selection and returns focus', async ({page}) => {
  await page.route('**/api/models', route => route.fulfill({contentType:'application/json',body:JSON.stringify([{provider:'openai',model:'test-model',label:'Pinned test model',good_for:['strategy']}])}));
  await page.goto('/projects/401');
  await page.getByRole('button',{name:'AI options',exact:true}).click();
  await page.getByRole('button',{name:'Auto',exact:true}).click();
  const search = page.getByRole('combobox',{name:'Search models',exact:true});
  await search.fill('Pinned test');
  await search.press('ArrowDown');
  await search.press('Enter');
  await expect(page.getByRole('dialog',{name:'Choose an AI model'})).toBeHidden();
  await expect(page.getByRole('button',{name:'Pinned test model',exact:true})).toBeFocused();
});

test('conversation drafts survive project navigation and IME Enter does not submit', async ({page}) => {
  await page.goto('/projects/401');
  const composer = page.getByRole('textbox',{name:'Brainstorm message'});
  await composer.fill('保留这段文字');
  await composer.dispatchEvent('keydown',{key:'Enter',code:'Enter',isComposing:true});
  await expect(composer).toHaveValue('保留这段文字');
  await expect(page.getByRole('button',{name:'Stop',exact:true})).toBeHidden();
  await page.getByRole('tab',{name:'Brief',exact:true}).click();
  await page.getByRole('tab',{name:'Sources',exact:true}).click();
  await page.getByRole('tab',{name:'Work',exact:true}).click();
  await expect(composer).toHaveValue('保留这段文字');
});
