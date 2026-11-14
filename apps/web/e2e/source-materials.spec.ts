import { test, expect, Page } from '@playwright/test';
const source={id:901,project_id:401,title:'Neighbourhood notes',source_type:'text',content:'Local reference',url:'',file_path:'reference.txt',mime_type:'text/plain',file_size:100};
async function mockWorkspace(page:Page){
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');let body:unknown=[];
  if(path==='/projects/401')body={id:401,name:'Morrow House',project_type:'hotel',stage:'strategy'};
  if(path==='/projects/401/brief')body={content_json:'{}',content_markdown:''};
  if(path==='/projects/401/brief-fields')body={fields:[]};
  if(path==='/projects/401/workflow')body=[{id:1,step_key:'intake',label:'Project Intake',status:'active',order_index:0}];
  if(path==='/projects/401/source-materials')body=[source];
  if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:': connected\n\n'});
  await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
 });
}
test.beforeEach(async ({page})=>{await mockWorkspace(page);await page.setViewportSize({width:1440,height:900});});

test('source load failure is visible and retry restores the list',async ({page})=>{
 let fail=true;await page.route('**/api/projects/401/source-materials',route=>fail?route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Sources temporarily unavailable"}'}):route.fallback());
 await page.goto('/projects/401');await page.getByRole('tab',{name:'Sources',exact:true}).click();const panel=page.getByRole('region',{name:'Source materials'});
 await expect(panel.getByRole('alert')).toContainText('Sources temporarily unavailable');fail=false;
 await panel.getByRole('button',{name:'Retry sources'}).click();await panel.getByRole('button',{name:/1 file/}).click();
 await expect(panel.getByText('Neighbourhood notes',{exact:true})).toBeVisible();
});

test('partial uploads keep successful files and continue after a failed file',async ({page})=>{
 let id=902;await page.route('**/api/projects/401/source-materials/upload',async route=>{
  const content=route.request().postDataBuffer()?.toString()||'';
  if(content.includes('broken.txt'))return route.fulfill({status:422,contentType:'application/json',body:'{"detail":"File could not be read"}'});
  const title=content.includes('first.txt')?'First reference':'Last reference';
  await route.fulfill({contentType:'application/json',body:JSON.stringify({...source,id:id++,title})});
 });
 await page.goto('/projects/401');await page.getByRole('tab',{name:'Sources',exact:true}).click();const panel=page.getByRole('region',{name:'Source materials'});
 await panel.locator('input[type=file]').setInputFiles([{name:'first.txt',mimeType:'text/plain',buffer:Buffer.from('First')},{name:'broken.txt',mimeType:'text/plain',buffer:Buffer.from('Broken')},{name:'last.txt',mimeType:'text/plain',buffer:Buffer.from('Last')}]);
 await expect(panel.getByText('First reference',{exact:true})).toBeVisible();await expect(panel.getByText('Last reference',{exact:true})).toBeVisible();
 await expect(panel.getByRole('alert')).toContainText('broken.txt: File could not be read');
 await expect(panel.getByRole('status')).toContainText('2 sources uploaded.');
});

test('source removal requires confirmation and failed deletion remains retryable',async ({page})=>{
 let calls=0;await page.route('**/api/source-materials/901',route=>route.fulfill(++calls===1?{status:503,contentType:'application/json',body:'{"detail":"Please retry removal"}'}:{contentType:'application/json',body:'{"ok":true}'}));
 await page.goto('/projects/401');await page.getByRole('tab',{name:'Sources',exact:true}).click();const panel=page.getByRole('region',{name:'Source materials'});
 await panel.getByRole('button',{name:/1 file/}).click();await panel.getByRole('button',{name:'Remove Neighbourhood notes'}).click();expect(calls).toBe(0);
 await panel.getByRole('button',{name:'Keep source'}).click();expect(calls).toBe(0);
 await panel.getByRole('button',{name:'Remove Neighbourhood notes'}).click();await panel.getByRole('button',{name:'Remove source',exact:true}).click();
 await expect(panel.getByRole('alert')).toContainText('Please retry removal');await expect(panel.getByText('Neighbourhood notes',{exact:true})).toBeVisible();
 await panel.getByRole('button',{name:'Remove source',exact:true}).click();await expect(panel.getByText('Neighbourhood notes',{exact:true})).toBeHidden();expect(calls).toBe(2);
});
