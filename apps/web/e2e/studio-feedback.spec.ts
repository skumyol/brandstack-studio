import { test, expect, Page } from '@playwright/test';

const output={id:501,project_id:401,title:'Neighbourhood, considered',output_type:'positioning',content_markdown:'A place to belong.',status:'reviewed',version:1};
const feedback={id:901,project_id:401,output_document_id:501,stakeholder:'Jordan Lee',feedback_text:'Make the local partnerships more specific.',status:'open',severity:'normal',action:'comment',created_at:'2026-11-01T07:30:00'};
async function mockWorkspace(page:Page){
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');let body:unknown=[];
    if(path==='/projects/401')body={id:401,name:'Morrow House',project_type:'hotel',stage:'strategy'};
    if(path==='/projects/401/outputs')body=[output];
    if(path==='/projects/401/feedback')body=[feedback];
    if(path==='/projects/401/brief')body={content_json:'{}',content_markdown:''};
    if(path==='/projects/401/brief-fields')body={fields:[]};
    if(path==='/projects/401/workflow')body=[{id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0}];
    if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:': connected\n\n'});
    await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
  });
}
async function openInbox(page:Page){
  await page.goto('/projects/401');
  await page.getByRole('tab',{name:/Outputs/}).click();
  await page.getByRole('button',{name:/^Client feedback/}).click();
  return page.getByRole('region',{name:'Client feedback inbox'});
}

test.describe('studio feedback inbox',()=>{
  test.beforeEach(async({page})=>{await mockWorkspace(page);await page.setViewportSize({width:1440,height:1000});});
  test('failed feedback loads leave saved work usable and offer a retry',async({page})=>{
    let failed=true;
    await page.route('**/api/projects/401/feedback',route=>failed?route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Client feedback temporarily unavailable"}'}):route.fallback());
    await page.goto('/projects/401');await page.getByRole('tab',{name:/Outputs/}).click();await expect(page.getByRole('button',{name:output.title,exact:true})).toBeVisible();
    await page.getByRole('button',{name:/^Client feedback/}).click();const inbox=page.getByRole('region',{name:'Client feedback inbox'});
    await expect(inbox.getByRole('alert')).toContainText('Client feedback temporarily unavailable');
    failed=false;await inbox.getByRole('button',{name:'Retry feedback',exact:true}).click();
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await expect(inbox.getByText(output.title,{exact:true})).toBeVisible();
    await inbox.getByRole('button',{name:'Open output',exact:true}).click();
    await expect(page.getByRole('textbox',{name:'Output content'})).toHaveValue(output.content_markdown);
  });

  test('addressing and reopening feedback preserves the message and recovers from a failed save',async({page})=>{
    let item={...feedback},calls=0;
    await page.route('**/api/projects/401/feedback',route=>route.fulfill({contentType:'application/json',body:JSON.stringify([item])}));
    await page.route('**/api/feedback/901',route=>{
      if(++calls===1)return route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Please retry updating feedback"}'});
      item={...item,status:route.request().postDataJSON().status};return route.fulfill({contentType:'application/json',body:JSON.stringify(item)});
    });
    const inbox=await openInbox(page);
    await inbox.getByRole('button',{name:'Mark addressed',exact:true}).click();
    await expect(inbox.getByRole('alert')).toContainText('Please retry updating feedback');
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await inbox.getByRole('button',{name:'Mark addressed',exact:true}).click();
    await expect(inbox.getByRole('heading',{name:"You're up to date."})).toBeVisible();
    await inbox.getByRole('button',{name:'Addressed',exact:true}).click();
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await inbox.getByRole('button',{name:'Reopen feedback',exact:true}).click();
    await inbox.getByRole('button',{name:'To address',exact:true}).click();
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();expect(calls).toBe(3);
  });

  test('a live comment refreshes the inbox and open badge without reloading the workspace',async({page})=>{
    await page.addInitScript(()=>{
      class TestSource extends EventTarget {
        onerror=null;
        constructor(..._args:unknown[]){super();(window as any).feedbackSource=this;}
        close(){}
      }
      window.EventSource=TestSource as unknown as typeof EventSource;
    });
    let items:unknown[]=[];
    await page.route('**/api/projects/401/feedback',route=>route.fulfill({contentType:'application/json',body:JSON.stringify(items)}));
    const inbox=await openInbox(page);await expect(inbox.getByText('Room for a conversation.')).toBeVisible();
    items=[feedback];
    await page.evaluate(()=>{(window as any).feedbackSource.dispatchEvent(new MessageEvent('client_feedback',{data:JSON.stringify({feedback_id:901})}));});
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await expect(page.getByRole('button',{name:'Client feedback 1',exact:true})).toBeVisible();
  });

  for(const width of [375,768])test(`feedback stays readable and actionable at ${width}px`,async({page})=>{
    await page.setViewportSize({width,height:900});const inbox=await openInbox(page);
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await expect(inbox.getByRole('button',{name:'Mark addressed',exact:true})).toBeInViewport();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`.playwright-mcp/studio-feedback-${width}.png`,fullPage:true});
  });
});

test('a real client comment reaches the studio inbox and can be followed up',async({browser,baseURL})=>{
  const studio=await browser.newContext({viewport:{width:1440,height:1000}});
  const client=await browser.newContext();const target=baseURL!;
  async function post(path:string,data:unknown){const response=await studio.request.post(`${target}/api${path}`,{data});expect(response.ok()).toBeTruthy();return response.json();}
  try{
    await post('/auth/register',{name:'Studio inbox QA',email:`inbox-${Date.now()}@brandstack.dev`,password:'password123'});
    const project=await post('/projects',{name:'Morrow inbox review',project_type:'hotel'});
    const direction=await post(`/projects/${project.id}/outputs`,{title:output.title,output_type:'positioning',content_markdown:output.content_markdown});
    const share=await studio.request.post(`${target}/api/outputs/${direction.id}/submit`,{data:{}});expect(share.ok()).toBeTruthy();
    const access=await post(`/projects/${project.id}/client-access`,{role:'commenter',expires_days:7});
    const ownerPage=await studio.newPage();await ownerPage.goto(`${target}/projects/${project.id}`);await ownerPage.getByRole('tab',{name:/Outputs/}).click();
    await ownerPage.getByRole('button',{name:/^Client feedback/}).click();const inbox=ownerPage.getByRole('region',{name:'Client feedback inbox'});
    await expect(inbox.getByText('Room for a conversation.')).toBeVisible();
    const clientPage=await client.newPage();await clientPage.goto(`${target}/client/${access.token}`);
    await clientPage.getByRole('button',{name:'Read direction',exact:true}).click();
    await clientPage.getByRole('button',{name:'Comment',exact:true}).click();
    await clientPage.getByRole('textbox').fill(feedback.feedback_text);await clientPage.getByRole('button',{name:'Send comment',exact:true}).click();
    await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await inbox.getByRole('button',{name:'Mark addressed',exact:true}).click();
    await expect(inbox.getByRole('heading',{name:"You're up to date."})).toBeVisible();
    await clientPage.reload();await expect(clientPage.locator('#feedback-history')).toContainText(feedback.feedback_text);
    await inbox.getByRole('button',{name:'Addressed',exact:true}).click();await expect(inbox.getByText(feedback.feedback_text,{exact:true})).toBeVisible();
    await ownerPage.screenshot({path:'.playwright-mcp/studio-feedback-production.png',fullPage:true});
    await clientPage.getByRole('button',{name:'Read direction',exact:true}).click();
    await clientPage.getByRole('button',{name:'Approve',exact:true}).click();
    const signature=clientPage.getByRole('dialog');await signature.getByLabel('Full name').fill('Jordan Lee');
    await signature.getByRole('checkbox').check();await signature.getByRole('button',{name:'Confirm approval'}).click();await expect(signature).toBeHidden();
    await ownerPage.getByRole('tab',{name:/Outputs/}).click();await ownerPage.getByRole('button',{name:'Saved outputs',exact:true}).click();
    await expect(ownerPage.getByRole('combobox',{name:`Status for ${output.title}`})).toHaveValue('approved');
    const library=ownerPage.getByRole('complementary').filter({has:ownerPage.getByRole('heading',{name:'Outputs',exact:true})});
    await library.getByRole('button',{name:'Approvals',exact:true}).click();await expect(library.getByText(/Jordan Lee \(client\)/)).toBeVisible();
    await library.getByRole('button',{name:'Edit',exact:true}).click();
    await expect(library.getByText(/Saving changes creates a private draft/)).toBeVisible();
    await library.getByRole('textbox',{name:'Output content'}).fill('A revised direction awaiting a fresh review.');
    await library.getByRole('button',{name:'Save',exact:true}).click();
    await expect(ownerPage.getByRole('combobox',{name:`Status for ${output.title}`})).toHaveValue('draft');
    await clientPage.reload();await expect(clientPage.getByText('Nothing shared yet.')).toBeVisible();
    await library.getByRole('button',{name:'Submit',exact:true}).click();
    await expect(ownerPage.getByRole('combobox',{name:`Status for ${output.title}`})).toHaveValue('reviewed');
    await clientPage.reload();await clientPage.getByRole('button',{name:'Read direction',exact:true}).click();
    await expect(clientPage.getByText('A revised direction awaiting a fresh review.',{exact:true})).toBeVisible();
    await expect(clientPage.getByText('0 of 1 outputs approved',{exact:true})).toBeVisible();
  }finally{await studio.close();await client.close();}
});


test('sharing shows the exact visible directions and keeps private drafts out of the list',async({page})=>{
  await mockWorkspace(page);
  await page.route('**/api/projects/401/outputs',route=>route.fulfill({contentType:'application/json',body:JSON.stringify([output,{...output,id:502,title:'Internal supplier budget',status:'draft'},{...output,id:503,title:'Approved direction',status:'approved'}])}));
  await page.goto('/projects/401');await page.getByRole('button',{name:'Share review',exact:true}).click();
  const shared=page.getByRole('region',{name:'Work visible to clients'});
  await expect(shared.getByRole('heading')).toHaveText('2 outputs are visible to clients');
  await expect(shared.getByText(output.title,{exact:true})).toBeVisible();
  await expect(shared.getByText('Approved direction',{exact:true})).toBeVisible();
  await expect(shared.getByText('Internal supplier budget',{exact:true})).toBeHidden();
});

test('sharing an empty project explains what the client will see',async({page})=>{
  await mockWorkspace(page);await page.route('**/api/projects/401/outputs',route=>route.fulfill({contentType:'application/json',body:'[]'}));
  await page.goto('/projects/401');await page.getByRole('button',{name:'Share review',exact:true}).click();
  const shared=page.getByRole('region',{name:'Work visible to clients'});
  await expect(shared.getByText('0 outputs are visible to clients')).toBeVisible();
  await expect(shared.getByText(/The client will see an empty review/)).toBeVisible();
});

test('failed visibility checks in sharing have an explicit retry',async({page})=>{
  await mockWorkspace(page);await page.goto('/projects/401');await page.getByRole('tab',{name:/Outputs/}).click();await expect(page.getByRole('button',{name:output.title,exact:true})).toBeVisible();
  let failed=true;await page.route('**/api/projects/401/outputs',route=>failed?route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Shared work unavailable"}'}):route.fallback());
  await page.getByRole('button',{name:'Share review',exact:true}).click();const shared=page.getByRole('region',{name:'Work visible to clients'});
  await expect(shared.getByRole('alert')).toContainText('Shared work unavailable');failed=false;
  await shared.getByRole('button',{name:'Retry shared work'}).click();
  await expect(shared.getByText('1 output is visible to clients')).toBeVisible();
});
