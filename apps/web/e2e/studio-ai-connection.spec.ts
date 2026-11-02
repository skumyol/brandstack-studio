import {test,expect} from '@playwright/test';

test('a new studio receives an explicitly labeled preview through the real AI stream',async({browser,baseURL})=>{
 const context=await browser.newContext({viewport:{width:1440,height:1000}});const target=baseURL!;
 try{
  const registered=await context.request.post(`${target}/api/auth/register`,{data:{name:'Preview QA',email:`preview-${Date.now()}@brandstack.dev`,password:'password123'}});expect(registered.ok()).toBeTruthy();
  const created=await context.request.post(`${target}/api/projects`,{data:{name:'Morrow preview',project_type:'hotel'}});expect(created.ok()).toBeTruthy();const project=await created.json();
  const page=await context.newPage();const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto(`${target}/projects/${project.id}`);
  await expect(page.getByText('Preview mode.',{exact:true})).toBeVisible();
  await page.getByRole('textbox',{name:'Brainstorm message'}).fill('Explore a neighbourhood direction.');
  await page.getByRole('button',{name:'Send',exact:true}).click();
  await expect(page.getByText('Preview response',{exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Stop',exact:true})).toBeHidden({timeout:20000});
  await expect(page.getByRole('heading',{name:'Example response',exact:true})).toBeVisible();
  await expect(page.getByText('A place you come to know.',{exact:true})).toBeVisible();
  const history=await context.request.get(`${target}/api/projects/${project.id}/chat/messages`);expect(history.ok()).toBeTruthy();
  expect((await history.json()).some((message:any)=>message.role==='assistant'&&message.provider==='mock')).toBe(true);
  await page.screenshot({path:'.playwright-mcp/studio-preview-mode-production.png',fullPage:true});
  expect(errors).toEqual([]);
 }finally{await context.close();}
});
