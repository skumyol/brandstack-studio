import {test,expect,Page} from '@playwright/test';
const svg='<svg xmlns="http://www.w3.org/2000/svg" width="160" height="40" viewBox="0 0 160 40"><text x="4" y="28" fill="#365b47" font-size="20">FIELDWORK</text></svg>';
const organizations=[{id:11,name:'Fieldwork Studio',slug:'fieldwork',primary_color:'#202d28',secondary_color:'#f7f7f2',portal_welcome_message:'Welcome to the work.',logo_url:''},{id:12,name:'Second Studio',slug:'second',primary_color:'#112233',secondary_color:'#fafafa',portal_welcome_message:'A different welcome.',logo_url:''}];
async function mockSettings(page:Page){
 await page.route('**/api/**',async route=>{const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
  if(path==='/organizations')return route.fulfill({contentType:'application/json',body:JSON.stringify(organizations)});
  if(path.endsWith('.svg'))return route.fulfill({contentType:'image/svg+xml',body:svg});
  return route.fulfill({contentType:'application/json',body:'[]'});
 });
}

test('logo upload failures keep the selection and color drafts for retry',async({page})=>{
 await mockSettings(page);let calls=0;
 await page.route('**/api/organizations/11/logo',route=>route.fulfill(++calls===1?{status:503,contentType:'application/json',body:'{"detail":"Please retry the logo upload"}'}:{contentType:'application/json',body:JSON.stringify({...organizations[0],logo_url:'/uploads/org-logos/studio.svg'})}));
 await page.goto('/settings');await page.getByLabel('Welcome message',{exact:true}).fill('An unsaved studio introduction.');
 await page.getByLabel('Studio logo',{exact:true}).setInputFiles({name:'fieldwork.svg',mimeType:'image/svg+xml',buffer:Buffer.from(svg)});
 const preview=page.getByRole('region',{name:'Studio branding preview'});
 await expect(preview.getByText('An unsaved studio introduction.',{exact:true})).toBeVisible();
 await preview.getByRole('button',{name:'Upload logo',exact:true}).click();await expect(preview.getByRole('alert')).toContainText('Please retry');
 await expect(page.getByLabel('Studio logo',{exact:true})).not.toHaveValue('');
 await preview.getByRole('button',{name:'Upload logo',exact:true}).click();await expect(preview.getByRole('status')).toContainText('Studio logo saved.');
 await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('An unsaved studio introduction.');expect(calls).toBe(2);
});

test('a late logo upload updates only the submitted studio',async({page})=>{
 await mockSettings(page);let release!:()=>void;const gate=new Promise<void>(resolve=>{release=resolve;});let calls=0;
 await page.route('**/api/organizations/11/logo',async route=>{calls++;await gate;return route.fulfill({contentType:'application/json',body:JSON.stringify({...organizations[0],logo_url:'/uploads/org-logos/studio.svg'})});});
 await page.goto('/settings');await page.getByLabel('Studio logo',{exact:true}).setInputFiles({name:'fieldwork.svg',mimeType:'image/svg+xml',buffer:Buffer.from(svg)});
 await page.getByRole('button',{name:'Upload logo',exact:true}).click();await expect.poll(()=>calls).toBe(1);
 await expect(page.getByRole('button',{name:'Save branding',exact:true})).toBeDisabled();
 await page.getByLabel('Organization',{exact:true}).selectOption('12');release();
 const preview=page.getByRole('region',{name:'Studio branding preview'});
 await expect(page.getByRole('button',{name:'Save branding',exact:true})).toBeEnabled();
 await expect(preview.getByText('Second Studio',{exact:true})).toBeVisible();await expect(preview.getByRole('img')).toBeHidden();
 await page.getByLabel('Organization',{exact:true}).selectOption('11');await expect(preview.getByRole('img')).toHaveAttribute('src','/api/uploads/org-logos/studio.svg');
});

test('oversized logo selections leave the existing branding usable',async({page})=>{
 await mockSettings(page);await page.goto('/settings');
 await page.getByLabel('Studio logo',{exact:true}).setInputFiles({name:'oversized.png',mimeType:'image/png',buffer:Buffer.alloc(2*1024*1024+1)});
 const preview=page.getByRole('region',{name:'Studio branding preview'});await expect(preview.getByRole('alert')).toContainText('2 MB or smaller');
 await expect(preview.getByRole('button',{name:'Upload logo',exact:true})).toBeHidden();
 await expect(page.getByRole('button',{name:'Save branding',exact:true})).toBeEnabled();
});

test('a real studio can preview, upload, display, and remove its client portal logo',async({browser,baseURL})=>{
 const studio=await browser.newContext({viewport:{width:1440,height:1000}});const client=await browser.newContext();const target=baseURL!;
 async function post(path:string,data:unknown){const response=await studio.request.post(`${target}/api${path}`,{data});expect(response.ok()).toBeTruthy();return response.json();}
 try{
  await post('/auth/register',{name:'Branding QA',email:`branding-${Date.now()}@brandstack.dev`,password:'password123'});
  const org=await post('/organizations',{name:`Fieldwork Studio ${Date.now()}`});
  const page=await studio.newPage();await page.goto(`${target}/settings`);
  await page.getByLabel('Primary color',{exact:true}).fill('#203c30');
  await page.getByLabel('Welcome message',{exact:true}).fill('A considered welcome from our studio.');
  await page.getByLabel('Studio logo',{exact:true}).setInputFiles({name:'fieldwork.svg',mimeType:'image/svg+xml',buffer:Buffer.from(svg)});
  const preview=page.getByRole('region',{name:'Studio branding preview'});
  await expect(preview.getByText('A considered welcome from our studio.',{exact:true})).toBeVisible();
  await preview.getByRole('button',{name:'Upload logo',exact:true}).click();await expect(preview.getByRole('status')).toContainText('Studio logo saved.');
  await page.getByRole('button',{name:'Save branding',exact:true}).click();await expect(page.getByText('Branding saved.',{exact:true})).toBeVisible();
  const project=await post('/projects',{name:'Morrow client identity',project_type:'hotel',org_id:org.id});
  const output=await post(`/projects/${project.id}/outputs`,{title:'A neighbourhood, considered',content_markdown:'A local welcome.'});
  await post(`/outputs/${output.id}/submit`,{});const access=await post(`/projects/${project.id}/client-access`,{role:'viewer'});
  const clientPage=await client.newPage();await clientPage.goto(`${target}/client/${access.token}`);
  const logo=clientPage.getByRole('img',{name:'Studio logo',exact:true});await expect(logo).toBeVisible();
  await expect.poll(()=>logo.evaluate((image:HTMLImageElement)=>image.naturalWidth)).toBeGreaterThan(0);
  await expect(clientPage.getByText('A considered welcome from our studio.',{exact:true})).toBeVisible();
  await page.screenshot({path:'.playwright-mcp/studio-branding-preview.png',fullPage:true});
  await preview.getByRole('button',{name:'Remove studio logo',exact:true}).click();await preview.getByRole('button',{name:'Keep logo',exact:true}).click();
  await expect(preview.getByRole('img')).toBeVisible();
  await preview.getByRole('button',{name:'Remove studio logo',exact:true}).click();await preview.getByRole('button',{name:'Remove logo',exact:true}).click();
  await expect(preview.getByRole('status')).toContainText('Studio logo removed.');
  await clientPage.reload();await expect(clientPage.getByRole('img',{name:'Studio logo',exact:true})).toBeHidden();
  await expect(clientPage.getByText('A considered welcome from our studio.',{exact:true})).toBeVisible();
 }finally{await studio.close();await client.close();}
});

test('branding previews fit a narrow screen while editing the welcome message',async({page})=>{
 await mockSettings(page);await page.setViewportSize({width:375,height:900});await page.goto('/settings');
 const message='Welcome to the next chapter. 一起探索品牌的新方向。';
 await page.getByLabel('Welcome message',{exact:true}).fill(message);
 const preview=page.getByRole('region',{name:'Studio branding preview'});
 await expect(preview.getByText(message,{exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:'.playwright-mcp/studio-branding-mobile.png',fullPage:true});
});
