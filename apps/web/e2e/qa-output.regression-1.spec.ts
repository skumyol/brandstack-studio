import { test, expect, Page } from '@playwright/test';

async function mockOutputs(page: Page, status='draft') {
  const project={id:401,name:'QA Hotel',project_type:'hotel',market:'Singapore',client_name:'QA',stage:'strategy',status:'active'};
  const outputs=[
    {id:501,project_id:401,title:'Original output',output_type:'positioning',content_markdown:'Original output content',status,version:1,agent_id:'brand_strategist',model_id:'mock'},
    {id:502,project_id:401,title:'Second output',output_type:'positioning',content_markdown:'Second output content',status,version:1,agent_id:'brand_strategist',model_id:'mock'},
  ];
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
    let body: unknown=[];
    if(path==='/projects/401')body=project;
    if(path==='/projects/401/outputs')body=outputs;
    if(path==='/projects/401/workflow')body=[{id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0}];
    if(path==='/projects/401/brief')body={content_markdown:'',content_json:'{}'};
    if(path==='/projects/401/brief-fields')body={fields:[],project_type:'hotel'};
    if(path==='/projects/401/outputs/events')return route.fulfill({status:200,contentType:'text/event-stream',body:': connected\n\n'});
    if(/^\/outputs\/\d+$/.test(path)&&route.request().method()==='PUT') {
      const output=outputs.find(item=>item.id===Number(path.split('/').pop()));
      if(output) {Object.assign(output,route.request().postDataJSON(),{version:output.version+1});body=output;}
    }
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  });
  return outputs;
}

function outputPanel(page: Page) {return page.getByRole('complementary').filter({has:page.getByRole('heading',{name:'Outputs',exact:true})});}
async function openOutputs(page: Page) {
  await page.setViewportSize({width:1440,height:900});
  await page.goto('/projects/401',{waitUntil:'domcontentloaded'});
  await page.getByRole('tab',{name:/Outputs/}).click();
  await expect(outputPanel(page).getByText('Original output',{exact:true})).toBeVisible();
}
function outputCard(page: Page,title='Original output') {return outputPanel(page).getByText(title,{exact:true}).locator('xpath=ancestor::*[@data-output-id][1]');}

// Regression: QA-011 — completing a save closed the editor and discarded newer output edits.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('output saves retain newer text and titles and block duplicate pending saves',async ({page},testInfo)=>{
  const outputs=await mockOutputs(page);
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>{release=resolve;});
  const submissions: any[]=[];
  await page.route('**/api/outputs/501',async route=>{
    submissions.push(route.request().postDataJSON());
    await gate;
    Object.assign(outputs[0],submissions[submissions.length-1]);
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(outputs[0])});
  });
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByLabel('Output title',{exact:true}).fill('First title');
  await panel.getByLabel('Output content',{exact:true}).fill('First content');
  await panel.getByRole('button',{name:'Save',exact:true}).click();
  await expect.poll(()=>submissions.length).toBe(1);
  await expect(panel.getByRole('button',{name:'Saving…',exact:true})).toBeDisabled();
  await panel.getByLabel('Output title',{exact:true}).fill('Newer title');
  await panel.getByLabel('Output content',{exact:true}).fill('Newer content while saving');
  release();
  await expect(panel.getByRole('button',{name:'Save',exact:true})).toBeEnabled();
  await expect(panel.getByLabel('Output title',{exact:true})).toHaveValue('Newer title');
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('Newer content while saving');
  await expect(panel.getByRole('status')).toContainText('Your newer changes still need saving');
  expect(submissions[0].content_markdown).toBe('First content');
  await page.screenshot({path:testInfo.outputPath('output-save-race-after.png')});
  await panel.getByRole('button',{name:'Save',exact:true}).click();
  await expect(panel.getByLabel('Output content',{exact:true})).toBeHidden();
  await expect(panel.getByText('Newer title',{exact:true})).toBeVisible();
  expect(submissions).toHaveLength(2);
  expect(submissions[1].content_markdown).toBe('Newer content while saving');
});

test('switching output editors preserves separate drafts',async ({page})=>{
  await mockOutputs(page);
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByLabel('Output content',{exact:true}).fill('First output unsaved draft');
  await outputCard(page,'Second output').getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByLabel('Output content',{exact:true}).fill('Second output unsaved draft');
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('First output unsaved draft');
  await outputCard(page,'Second output').getByRole('button',{name:'Edit',exact:true}).click();
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('Second output unsaved draft');
});

test('failed output saves show an error and retain a retryable draft',async ({page})=>{
  await mockOutputs(page);
  let attempts=0;
  const errors: string[]=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/api/outputs/501',route=>{
    attempts++;
    if(attempts>1)return route.fallback();
    return route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Output save unavailable"}'});
  });
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByLabel('Output content',{exact:true}).fill('Keep this draft');
  await panel.getByRole('button',{name:'Save',exact:true}).click();
  await expect(panel.getByRole('alert')).toContainText('Output save unavailable');
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('Keep this draft');
  await panel.getByRole('button',{name:'Save',exact:true}).click();
  await expect(panel.getByLabel('Output content',{exact:true})).toBeHidden();
  expect(errors).toEqual([]);
});

for(const action of [
  {label:'Critique',path:'critique'},
  {label:'History',path:'versions'},
  {label:'Approvals',path:'approvals'},
  {label:'Submit',path:'submit'},
]) {
  test(`failed ${action.label.toLowerCase()} requests remain visible and retryable`,async ({page})=>{
    await mockOutputs(page);
    const errors: string[]=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route(`**/api/outputs/501/${action.path}`,route=>route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Output action unavailable"}'}));
    await openOutputs(page);
    await outputCard(page).getByRole('button',{name:action.label,exact:true}).click();
    await expect(outputPanel(page).getByRole('alert')).toContainText('Output action unavailable');
    await expect(outputCard(page).getByRole('button',{name:action.label,exact:true})).toBeEnabled();
    expect(errors).toEqual([]);
  });
}

for(const label of ['Approve','Reject']) {
  test(`failed ${label.toLowerCase()} requests explain the failure without changing the output`,async ({page})=>{
    await mockOutputs(page,'reviewed');
    await page.route(`**/api/outputs/501/${label.toLowerCase()}`,route=>route.fulfill({status:403,contentType:'application/json',body:'{"detail":"Review permission denied"}'}));
    await openOutputs(page);
    await outputCard(page).getByRole('button',{name:label,exact:true}).click();
    await expect(outputPanel(page).getByRole('alert')).toContainText('Review permission denied');
    await expect(outputCard(page).getByRole('combobox',{name:'Status for Original output'})).toHaveValue('reviewed');
  });
}

test('late AI responses preserve text typed while the request was pending',async ({page})=>{
  await mockOutputs(page);
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let requests=0;
  await page.route('**/api/outputs/ask-ai',async route=>{
    requests++;
    await gate;
    await route.fulfill({status:200,contentType:'application/json',body:'{"response":"AI replacement"}'});
  });
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByRole('button',{name:'Ask AI',exact:true}).click();
  await expect.poll(()=>requests).toBe(1);
  await panel.getByLabel('Output content',{exact:true}).fill('Manually revised while waiting');
  release();
  await expect(panel.getByRole('alert')).toContainText('Your edits were kept');
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('Manually revised while waiting');
});

for(const format of [
  {label:'Markdown',path:'markdown',filename:'brandstack_export.md',message:'Export service unavailable'},
  {label:'Word',path:'docx',filename:'brandstack_export.docx',message:'Export failed'},
  {label:'PDF',path:'pdf',filename:'brandstack_export.pdf',message:'Export service unavailable'},
]) {
  test(`${format.label} export failures surface and a retry downloads the file`,async ({page})=>{
    await mockOutputs(page);
    let attempts=0;
    await page.route(`**/api/projects/401/exports/${format.path}?*`,route=>{
      attempts++;
      return route.fulfill(attempts===1 ? {status:503,contentType:'application/json',body:'{"detail":"Export service unavailable"}'} : {status:200,contentType:format.path==='pdf' ? 'application/pdf' : format.path==='docx' ? 'application/octet-stream' : 'text/markdown',body:'QA export payload'});
    });
    await openOutputs(page);
    const panel=outputPanel(page);
    await panel.getByRole('button',{name:'Export',exact:true}).click();
    await page.getByRole('dialog',{name:'Export project'}).getByRole('button',{name:format.label,exact:true}).click();
    await expect(page.getByRole('dialog',{name:'Export project'}).getByRole('alert')).toContainText(format.message);
    const download=page.waitForEvent('download');
    await page.getByRole('dialog',{name:'Export project'}).getByRole('button',{name:format.label,exact:true}).click();
    expect((await download).suggestedFilename()).toBe(format.filename);
  });
}

// Regression: QA-012 — an AI edit replaced the first matching text instead of the selected occurrence.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('AI edits replace exactly the selected repeated phrase',async ({page},testInfo)=>{
  await mockOutputs(page);
  let selected='';
  await page.route('**/api/outputs/ask-ai',route=>{
    selected=route.request().postDataJSON().selected_text;
    return route.fulfill({status:200,contentType:'application/json',body:'{"response":"Garden"}'});
  });
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  const input=panel.getByLabel('Output content',{exact:true});
  await input.fill('Hotel story. Hotel promise.');
  await input.evaluate((textarea: HTMLTextAreaElement)=>{const start=textarea.value.lastIndexOf('Hotel');textarea.focus();textarea.setSelectionRange(start,start+5);});
  await panel.getByRole('button',{name:'Ask AI',exact:true}).click();
  await expect(input).toHaveValue('Hotel story. Garden promise.');
  expect(selected).toBe('Hotel');
  await page.screenshot({path:testInfo.outputPath('output-ai-selection-after.png')});
});

test('editing the title during an AI response preserves the title and applies the text result',async ({page})=>{
  await mockOutputs(page);
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let requests=0;
  await page.route('**/api/outputs/ask-ai',async route=>{
    requests++;
    await gate;
    await route.fulfill({status:200,contentType:'application/json',body:'{"response":"New AI content"}'});
  });
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByRole('button',{name:'Ask AI',exact:true}).click();
  await expect.poll(()=>requests).toBe(1);
  await panel.getByLabel('Output title',{exact:true}).fill('New manual title');
  release();
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('New AI content');
  await expect(panel.getByLabel('Output title',{exact:true})).toHaveValue('New manual title');
});

test('a response from a cancelled edit cannot change a newly opened editor',async ({page})=>{
  await mockOutputs(page);
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let requests=0;
  await page.route('**/api/outputs/ask-ai',async route=>{
    requests++;
    await gate;
    await route.fulfill({status:200,contentType:'application/json',body:'{"response":"Stale AI result"}'});
  });
  await openOutputs(page);
  const panel=outputPanel(page);
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  await panel.getByRole('button',{name:'Ask AI',exact:true}).click();
  await expect.poll(()=>requests).toBe(1);
  await panel.getByRole('button',{name:'Cancel',exact:true}).click();
  await outputCard(page).getByRole('button',{name:'Edit',exact:true}).click();
  release();
  await expect(panel.getByRole('alert')).toContainText('Your edits were kept');
  await expect(panel.getByLabel('Output content',{exact:true})).toHaveValue('Original output content');
});
