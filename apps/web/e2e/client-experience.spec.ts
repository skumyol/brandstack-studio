import { test, expect, Page } from '@playwright/test';
const outputs = [
  {id:501,title:'Neighbourhood, considered',output_type:'positioning',status:'reviewed',content_markdown:'# A place to belong\n\n**Local knowledge**, personal recommendations.\n\n## The promise\n\nA considered welcome.'},
  {id:502,title:'Everyday discoveries',output_type:'brand_story',status:'reviewed',content_markdown:'The city begins at your door.'},
];
const view = {project_name:'Morrow House',project_type:'hotel',client_name:'Morrow Hospitality',role:'commenter',welcome_message:'Review our shared direction.',branding:{primary_color:'#202D28',secondary_color:'#F7F7F2'},outputs};
async function mockClient(page: Page, role='commenter') {
  await page.route('**/api/client/review-token**', async route => {
    const path = new URL(route.request().url()).pathname;
    const body = path.endsWith('/feedback') ? [] : path.endsWith('/presentation') ? outputs.map(output=>({id:output.id,title:output.title,content:output.content_markdown,narration:'Discover the neighbourhood.'})) : {...view,role};
    await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
  });
}
async function openFirst(page: Page) {
  await page.goto('/client/review-token');
  const article = page.locator('#output-501');
  await article.getByRole('button',{name:'Read direction',exact:true}).click();
  return article;
}
test.beforeEach(async ({page}) => { await mockClient(page); });

test('optional feedback failure does not hide shared work and can retry', async ({page}) => {
  let count=0;
  await page.route('**/api/client/review-token/feedback',route=>route.fulfill(++count===1 ? {status:503,contentType:'application/json',body:'{"detail":"Feedback unavailable"}'} : {contentType:'application/json',body:'[]'}));
  await page.goto('/client/review-token');
  await expect(page.getByRole('heading',{name:'Morrow House',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Retry feedback'}).click();
  await expect(page.getByText('No feedback yet.',{exact:false})).toBeVisible();
});

test('failed comments keep the direction and editable draft in place', async ({page}) => {
  let count=0;
  await page.route('**/api/client/review-token/feedback',route=> route.request().method()==='POST' ? route.fulfill(++count===1 ? {status:503,contentType:'application/json',body:'{"detail":"Please try again"}'} : {contentType:'application/json',body:'{"ok":true}'}) : route.fallback());
  const article = await openFirst(page);
  await article.getByRole('button',{name:'Comment',exact:true}).click();
  const draft=article.getByRole('textbox');
  await draft.fill('Keep the local references.');
  await article.getByRole('button',{name:'Send comment'}).click();
  await expect(article.getByRole('alert')).toContainText('Please try again');
  await expect(draft).toHaveValue('Keep the local references.');
  await expect(article.getByRole('heading',{name:'A place to belong'})).toBeVisible();
  await article.getByRole('button',{name:'Send comment'}).click();
  await expect(page.getByRole('status').filter({hasText:'Your comment was sent'})).toBeVisible();
  expect(count).toBe(2);
});

test('a delayed comment save guards duplicates and keeps newer text', async ({page}) => {
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>release=resolve);
  let count=0;
  await page.route('**/api/client/review-token/feedback',async route => {
    if(route.request().method()!=='POST') return route.fallback();
    count++; await gate; await route.fulfill({contentType:'application/json',body:'{"ok":true}'});
  });
  const article = await openFirst(page);
  await article.getByRole('button',{name:'Comment',exact:true}).click();
  await article.getByRole('textbox').fill('First thought');
  await article.getByRole('button',{name:'Send comment'}).click();
  await expect.poll(()=>count).toBe(1);
  await expect(article.getByRole('button',{name:'Sending…'})).toBeDisabled();
  await article.getByRole('textbox').fill('A newer thought');
  await article.locator('form').evaluate(el=>el.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true})));
  release();
  await expect(page.getByText('Your comment was sent. Your newer draft is still here.')).toBeVisible();
  await expect(article.getByRole('textbox')).toHaveValue('A newer thought');
  expect(count).toBe(1);
});

test('comments keep separate drafts across directions and collapsing content', async ({page}) => {
  const first=await openFirst(page);
  await first.getByRole('button',{name:'Comment',exact:true}).click();
  await first.getByRole('textbox').fill('First direction draft');
  await first.getByRole('button',{name:'Close reading'}).click();
  const second=page.locator('#output-502');
  await second.getByRole('button',{name:'Read direction'}).click();
  await second.getByRole('button',{name:'Comment',exact:true}).click();
  await second.getByRole('textbox').fill('Second direction draft');
  await first.getByRole('button',{name:'Read direction'}).click();
  await expect(first.getByRole('textbox')).toHaveValue('First direction draft');
  await expect(second.getByRole('textbox')).toHaveValue('Second direction draft');
});

test('signature failures keep the modal and allow retry without losing the signature', async ({page}) => {
  let count=0;
  await page.route('**/api/client/review-token/outputs/501/approve',route=>route.fulfill(++count===1 ? {status:503,contentType:'application/json',body:'{"detail":"Decision unavailable"}'} : {contentType:'application/json',body:'{"ok":true,"status":"approved"}'}));
  const article=await openFirst(page);
  const trigger=article.getByRole('button',{name:'Approve',exact:true});
  await trigger.click();
  const dialog=page.getByRole('dialog');
  await expect(dialog.getByLabel('Full name')).toBeFocused();
  await dialog.getByLabel('Full name').fill('Jordan Lee');
  await dialog.getByRole('checkbox').check();
  await dialog.getByRole('button',{name:'Confirm approval'}).click();
  await expect(dialog.getByRole('alert')).toContainText('Decision unavailable');
  await expect(dialog.getByLabel('Full name')).toHaveValue('Jordan Lee');
  await dialog.getByRole('button',{name:'Confirm approval'}).click();
  await expect(dialog).toBeHidden();
  await expect(article.getByRole('button',{name:'Approved',exact:true})).toBeDisabled();
  expect(count).toBe(2);
});

test('pending signatures cannot duplicate requests or close before the result', async ({page}) => {
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>release=resolve);
  let count=0;
  await page.route('**/api/client/review-token/outputs/501/approve',async route=>{count++;await gate;await route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Retry later"}'});});
  const article=await openFirst(page);await article.getByRole('button',{name:'Approve',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await dialog.getByLabel('Full name').fill('Jordan Lee');await dialog.getByRole('checkbox').check();
  await dialog.getByRole('button',{name:'Confirm approval'}).click();
  await expect.poll(()=>count).toBe(1);await page.keyboard.press('Escape');
  await expect(dialog).toBeVisible();await expect(dialog.getByRole('button',{name:'Cancel'})).toBeDisabled();
  await dialog.locator('form').evaluate(el=>el.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true})));release();
  await expect(dialog.getByRole('alert')).toContainText('Retry later');expect(count).toBe(1);
});

test('Escape returns focus to the decision trigger', async ({page}) => {
  const article=await openFirst(page);const trigger=article.getByRole('button',{name:'Request changes',exact:true});await trigger.click();
  await page.keyboard.press('Escape');await expect(page.getByRole('dialog')).toBeHidden();await expect(trigger).toBeFocused();
});

test('view-only reviews have readable content without decision controls', async ({page}) => {
  await mockClient(page,'viewer');const article=await openFirst(page);
  await expect(article.getByRole('heading',{name:'A place to belong'})).toBeVisible();
  await expect(article.getByRole('button',{name:'Approve',exact:true})).toBeHidden();
  await expect(article.getByRole('button',{name:'Comment',exact:true})).toBeHidden();
});

for (const width of [375,768,1440]) test(`client review fits at ${width}px`,async ({page})=>{
  await page.setViewportSize({width,height:900});const article=await openFirst(page);
  await expect(article.getByRole('heading',{name:'A place to belong'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:`.playwright-mcp/client-review-${width}-after.png`,fullPage:true});
});

test('guided presentation handles delayed slides and keyboard navigation after loading', async ({page}) => {
  let release!:()=>void;const gate=new Promise<void>(resolve=>release=resolve);
  await page.route('**/api/client/review-token/presentation',async route=>{await gate;await route.fallback();});
  await page.goto('/client/review-token/presentation');
  await expect(page.getByRole('status')).toContainText('Preparing the presentation');
  await expect(page.getByText('Your presentation is taking shape.')).toBeHidden();release();
  await expect(page.getByRole('heading',{name:'Neighbourhood, considered',exact:true})).toBeVisible();
  await page.locator('body').click({position:{x:5,y:5}});await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('heading',{name:'Everyday discoveries',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Next',exact:true})).toBeDisabled();
  await page.keyboard.press('Home');await expect(page.getByRole('button',{name:'Previous',exact:true})).toBeDisabled();
});

test('presentation failure has a retry and a route back to review', async ({page}) => {
  let fail=true;await page.route('**/api/client/review-token/presentation',route=>fail?route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Temporarily unavailable"}'}):route.fallback());
  await page.goto('/client/review-token/presentation');await expect(page.getByRole('button',{name:'Retry presentation'})).toBeVisible();fail=false;await page.getByRole('button',{name:'Retry presentation'}).click();
  await expect(page.getByRole('heading',{name:'Neighbourhood, considered',exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'Back to review'})).toHaveAttribute('href','/client/review-token');
});

async function fakeSockets(page: Page, initialSlide=0) {
  await page.addInitScript(({initialSlide})=>{
    const NativeWebSocket=window.WebSocket;
    (window as any).testSockets=[];
    (window as any).WebSocket=class {
      static OPEN=1;static CLOSED=3;readyState=1;onopen:any;onclose:any;onmessage:any;onerror:any;sent:string[]=[];
      constructor(public url:string){if(!url.includes("/presentation/"))return new NativeWebSocket(url) as any;(window as any).testSockets.push(this);setTimeout(()=>{this.onopen?.({});this.onmessage?.({data:JSON.stringify({type:'presenter_status',current_slide:initialSlide,client_count:2})});},10);}
      send(message:string){this.sent.push(message);}
      close(){this.readyState=3;this.onclose?.({});}
    };
  },{initialSlide});
}

test('live review follows the current slide on join and keeps questions after AI failure',async ({page})=>{
  await fakeSockets(page,1);
  await page.goto('/client/review-token/live?room=room-one');
  await expect(page.getByRole('heading',{name:'Everyday discoveries',exact:true})).toBeVisible();
  const question=page.getByRole('textbox',{name:'Ask about the direction'});
  await question.fill('How is this distinctive?');await page.getByRole('button',{name:'Ask question'}).click();
  await expect(question).toBeDisabled();
  await page.evaluate(()=>{(window as any).testSockets.at(-1).onmessage({data:JSON.stringify({type:'qa_error',message:'Please try again shortly.'})});});
  await expect(question).toBeEnabled();await expect(question).toHaveValue('How is this distinctive?');
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Please try again shortly.');
  await page.evaluate(()=>{(window as any).testSockets.at(-1).onmessage({data:JSON.stringify({type:'room_ended'})});});
  await expect(page.getByRole('status').filter({hasText:'This presentation has ended'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Ask question'})).toBeDisabled();
});

test('presenter keeps one socket for slide changes and exposes client reactions',async ({page})=>{
  await fakeSockets(page);
  let starts=0;
  await page.route('**/api/projects/401/outputs',route=>route.fulfill({contentType:'application/json',body:JSON.stringify(outputs.map((output,i)=>({...output,id:i+1,content_markdown:output.content_markdown,project_id:401})))}));
  await page.route('**/api/projects/401/presentation/start',route=>{starts++;return route.fulfill({contentType:'application/json',body:'{"room_id":"room-one"}'});});
  await page.goto('/projects/401/present');
  await expect(page.getByRole('heading',{name:'Neighbourhood, considered',exact:true})).toBeVisible();expect(starts).toBe(0);
  await page.getByRole('button',{name:'Start live session'}).click();
  await expect(page.getByRole('status').filter({hasText:'Connected · 2 clients'})).toBeVisible();
  await page.getByRole('button',{name:'Next',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Everyday discoveries',exact:true})).toBeVisible();
  const state=await page.evaluate(()=>({count:(window as any).testSockets.filter((socket:any)=>socket.readyState===1).length,sent:(window as any).testSockets.at(-1).sent.map((message:string)=>JSON.parse(message))}));
  expect(state.count).toBe(1);expect(state.sent).toContainEqual({type:'slide_change',slide_index:1});
  await page.evaluate(()=>{(window as any).testSockets.at(-1).onmessage({data:JSON.stringify({type:'raise_hand'})});});
  await expect(page.getByText('A client would like to speak.')).toBeVisible();
});

async function sharingWorkspace(page: Page) {
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');let body:unknown=[];
    if(path==='/projects/401')body={id:401,name:'Morrow House',project_type:'hotel',stage:'strategy'};
    if(path==='/projects/401/brief')body={content_json:'{}',content_markdown:''};
    if(path==='/projects/401/brief-fields')body={fields:[]};
    if(path==='/projects/401/workflow')body=[{id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0}];
    if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:': connected\n\n'});
    await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
  });
}

test('studio can create review links, recover from failures, and confirm revocation',async ({page})=>{
  await sharingWorkspace(page);let attempts=0;let deletes=0;let created:unknown;
  await page.route('**/api/projects/401/client-access',async route=>{
    if(route.request().method()!=='POST')return route.fulfill({contentType:'application/json',body:'[]'});
    attempts++;created=route.request().postDataJSON();
    await route.fulfill(attempts===1?{status:503,contentType:'application/json',body:'{"detail":"Please retry creating the link"}'}:{contentType:'application/json',body:JSON.stringify({id:11,email:'client@example.com',token:'new-review-token',role:'commenter',expires_at:'2030-01-01T00:00:00'})});
  });
  await page.route('**/api/projects/401/client-access/11',route=>{deletes++;return route.fulfill({contentType:'application/json',body:'{"ok":true}'});});
  await page.goto('/projects/401');await page.getByRole('button',{name:'Share review',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await dialog.getByLabel('Recipient email (optional)').fill('client@example.com');
  await dialog.getByRole('button',{name:'Create review link'}).click();
  await expect(dialog.getByRole('alert')).toContainText('Please retry creating the link');
  await expect(dialog.getByLabel('Recipient email (optional)')).toHaveValue('client@example.com');
  await dialog.getByRole('button',{name:'Create review link'}).click();
  await expect(dialog.getByRole('textbox',{name:'Review link for client@example.com'})).toHaveValue(/\/client\/new-review-token$/);
  expect(created).toEqual({email:'client@example.com',role:'commenter',expires_days:30});
  await dialog.getByRole('button',{name:'Revoke',exact:true}).click();expect(deletes).toBe(0);
  await dialog.getByRole('button',{name:'Keep access'}).click();expect(deletes).toBe(0);
  await dialog.getByRole('button',{name:'Revoke',exact:true}).click();await dialog.getByRole('button',{name:'Revoke link',exact:true}).click();
  await expect(dialog.getByRole('textbox',{name:'Review link for client@example.com'})).toBeHidden();expect(deletes).toBe(1);
});

test('the entry page gives clear paths into the studio at mobile width',async ({page})=>{
  await page.setViewportSize({width:375,height:812});await page.goto('/');
  await expect(page.getByRole('heading',{level:1})).toContainText('Make the thinking');
  await expect(page.getByRole('link',{name:'Create studio account'})).toHaveAttribute('href','/register');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:'.playwright-mcp/studio-entry-mobile.png',fullPage:true});
});

test('strategy tables and ordered recommendations render as readable content',async ({page})=>{
  await page.route('**/api/client/review-token',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({...view,outputs:[{...outputs[0],content_markdown:'## Routes\n\n| Territory | Point of view |\n| --- | --- |\n| Neighbourhood | A considered welcome |\n\n1. Start with local knowledge\n2. Build a personal ritual\n\n> A place to belong.'}]})}));
  await page.setViewportSize({width:375,height:900});await openFirst(page);
  await expect(page.getByRole('table')).toBeVisible();await expect(page.getByRole('columnheader',{name:'Territory'})).toBeVisible();
  await expect(page.locator('#output-501 ol')).toContainText('Start with local knowledge');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

test('a recorded approval returns focus to the direction when the approval button becomes disabled',async({page})=>{
 await page.route('**/api/client/review-token/outputs/501/approve',route=>route.fulfill({contentType:'application/json',body:'{"ok":true,"status":"approved"}'}));
 const article=await openFirst(page);await article.getByRole('button',{name:'Approve',exact:true}).click();
 const dialog=page.getByRole('dialog');await dialog.getByLabel('Full name').fill('Jordan Lee');await dialog.getByRole('checkbox').check();
 await dialog.getByRole('button',{name:'Confirm approval'}).click();await expect(dialog).toBeHidden();
 await expect(article.getByRole('button',{name:'Approved',exact:true})).toBeDisabled();
 await expect(article.getByRole('button',{name:'Close reading',exact:true})).toBeFocused();
});
