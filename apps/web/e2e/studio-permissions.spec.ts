import {test,expect,Page} from '@playwright/test';
const project={id:401,name:'Morrow House',project_type:'hotel',client_name:'Morrow Hospitality',market:'Singapore',stage:'strategy',can_edit:false};
const output={id:501,project_id:401,title:'A neighbourhood, considered',output_type:'positioning',content_markdown:'# A place to belong\n\nLocal knowledge with a point of view.',status:'draft',version:1};
async function mockReader(page:Page){
 await page.route('**/api/**',async route=>{const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');let body:unknown=[];
  if(path==='/projects/401')body=project;if(path==='/projects/401/outputs')body=[output];
  if(path==='/projects/401/workflow')body=Array.from({length:16},(_,i)=>({id:i+1,step_key:i?'step_'+i:'intake',label:i?'Brand development '+i:'Project Intake',status:i?'blocked':'active',order_index:i}));
  if(path==='/projects/401/brief')body={content_markdown:'# The studio brief\n\nA considered local welcome.'};
  if(path==='/projects/401/chat/threads')body=[{id:701,title:'Studio conversation',workflow_step:'intake',message_count:1}];
  if(path==='/projects/401/chat/messages')body=[{id:1,role:'assistant',content:'The conversation begins with place.',provider:'deepseek'}];
  if(path==='/projects/401/source-materials')body=[{id:801,title:'Local knowledge notes',source_type:'text',content:'A local reference.',file_path:'notes.txt',mime_type:'text/plain'}];
  if(path==='/projects/401/feedback')body=[{id:901,project_id:401,output_document_id:501,stakeholder:'Jordan',feedback_text:'Explore the local partnerships.',status:'open',action:'comment',created_at:'2026-11-01T07:30:00'}];
  if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:': connected\n\n'});
  await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
 });
}

test('viewers can read project work without editing or sharing controls',async({page})=>{
 await mockReader(page);const writes:string[]=[];page.on('request',request=>{if(request.url().includes('/api/')&&request.method()!=='GET')writes.push(request.url());});
 await page.goto('/projects/401');await expect(page.getByText('View-only access',{exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{name:output.title,exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Share review',exact:true})).toBeHidden();await expect(page.getByRole('button',{name:'Edit',exact:true})).toBeHidden();
 await expect(page.getByRole('textbox')).toHaveCount(0);
 await page.getByRole('button',{name:'Project brief',exact:true}).click();await expect(page.getByText('A considered local welcome.',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Conversations',exact:true}).click();await page.getByRole('button',{name:/Studio conversation/}).click();
 await expect(page.getByText('The conversation begins with place.',{exact:true})).toBeVisible();await expect(page.getByRole('button',{name:'Send',exact:true})).toBeHidden();
 await page.getByRole('button',{name:'Client feedback',exact:true}).click();await expect(page.getByText('Explore the local partnerships.',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Mark addressed',exact:true})).toBeHidden();await page.getByRole('button',{name:'Open output',exact:true}).click();
 await expect(page.getByRole('heading',{name:output.title,exact:true})).toBeFocused();
 await page.getByRole('button',{name:'Source materials',exact:true}).click();await expect(page.getByRole('link',{name:'Download source'})).toHaveAttribute('href','/api/source-materials/801/download');
 await expect(page.getByRole('button',{name:/Upload/})).toBeHidden();expect(writes).toEqual([]);
});

test('read-only project sections recover from errors without losing the saved directions',async({page})=>{
 await mockReader(page);let failed=true;await page.route('**/api/projects/401/brief',route=>failed?route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Brief temporarily unavailable"}'}):route.fallback());
 await page.goto('/projects/401');await page.getByRole('button',{name:'Project brief',exact:true}).click();await expect(page.getByRole('main').getByRole('alert')).toContainText('Brief temporarily unavailable');
 failed=false;await page.getByRole('button',{name:'Retry brief',exact:true}).click();await expect(page.getByText('A considered local welcome.',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Saved directions',exact:true}).click();await expect(page.getByRole('heading',{name:output.title,exact:true})).toBeVisible();
});

test('read-only mobile views prioritize the work and keep progress accessible',async({page})=>{
 await mockReader(page);await page.setViewportSize({width:375,height:1000});await page.goto('/projects/401');
 await expect(page.getByRole('heading',{name:output.title,exact:true})).toBeInViewport();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.getByText('Project progress / 0 of 16 steps complete',{exact:true}).click();await expect(page.locator('details').getByText('Brand development 15',{exact:true})).toBeVisible();
 await page.screenshot({path:'.playwright-mcp/studio-reader-mobile.png',fullPage:true});
});

test('a real organization viewer can read but cannot edit or publish the studio work',async({browser,baseURL})=>{
 const owner=await browser.newContext(),reader=await browser.newContext({viewport:{width:1440,height:1000}});const target=baseURL!,stamp=Date.now();
 async function post(path:string,data:unknown){const response=await owner.request.post(`${target}/api${path}`,{data});expect(response.ok()).toBeTruthy();return response.json();}
 try{
  await post('/auth/register',{name:'Agency owner',email:`role-owner-${stamp}@brandstack.dev`,password:'password123'});
  const registration=await reader.request.post(`${target}/api/auth/register`,{data:{name:'Studio reader',email:`role-viewer-${stamp}@brandstack.dev`,password:'password123'}});expect(registration.ok()).toBeTruthy();const user=(await registration.json()).user;
  const org=await post('/organizations',{name:`Agency roles ${stamp}`});await post(`/organizations/${org.id}/members`,{email:user.email,role:'viewer'});
  const project=await post('/projects',{name:'Morrow agency review',org_id:org.id});const direction=await post(`/projects/${project.id}/outputs`,{title:output.title,content_markdown:output.content_markdown});
  const page=await reader.newPage();await page.goto(`${target}/projects/${project.id}`);await expect(page.getByText('View-only access',{exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:output.title,exact:true})).toBeVisible();
  const edit=await reader.request.put(`${target}/api/outputs/${direction.id}`,{data:{content_markdown:'Unauthorized edit'}});expect(edit.status()).toBe(403);
  const share=await reader.request.post(`${target}/api/projects/${project.id}/client-access`,{data:{role:'commenter'}});expect(share.status()).toBe(403);
  await page.screenshot({path:'.playwright-mcp/studio-reader-production.png',fullPage:true});
  const promoted=await owner.request.patch(`${target}/api/organizations/${org.id}/members/${user.id}`,{data:{role:'member'}});expect(promoted.ok()).toBeTruthy();
  await page.reload();await expect(page.getByRole('textbox',{name:'Brainstorm message'})).toBeVisible();
  const authorized=await reader.request.put(`${target}/api/outputs/${direction.id}`,{data:{content_markdown:'An authorized member direction.'}});expect(authorized.ok()).toBeTruthy();
 }finally{await owner.close();await reader.close();}
});
