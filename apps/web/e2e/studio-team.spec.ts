import {test,expect,Page} from '@playwright/test';

const owner={org_id:11,user_id:1,name:'Studio owner',email:'owner@fieldwork.dev',role:'owner'};
const colleague={org_id:11,user_id:2,name:'Jordan',email:'jordan@fieldwork.dev',role:'member'};
async function mockTeam(page:Page){
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
  let body:unknown=[];
  if(path==='/organizations')body=[{id:11,name:'Fieldwork Studio',can_manage:true},{id:12,name:'Second Studio',can_manage:false}];
  if(path==='/auth/me')body={id:1};
  if(path==='/organizations/11/members')body=[owner,colleague];
  if(path==='/organizations/12/members')body=[{...owner,org_id:12,role:'viewer'}];
  await route.fulfill({contentType:'application/json',body:JSON.stringify(body)});
 });
}

test('team loading and adding access recover without losing the entered email',async({page})=>{
 await mockTeam(page);let unavailable=true,adds=0;
 await page.route('**/api/organizations/11/members',async route=>{
  if(route.request().method()==='POST')return route.fulfill(++adds===1?{status:503,contentType:'application/json',body:'{"detail":"Please retry adding this teammate"}'}:{contentType:'application/json',body:JSON.stringify({...colleague,user_id:3,email:'new@fieldwork.dev',role:'viewer'})});
  return route.fulfill(unavailable?{status:503,contentType:'application/json',body:'{"detail":"Team unavailable"}'}:{contentType:'application/json',body:JSON.stringify([owner,colleague])});
 });
 await page.goto('/settings');const team=page.getByRole('region',{name:'Studio team'});
 await expect(team.getByRole('alert')).toContainText('Team unavailable');unavailable=false;await team.getByRole('button',{name:'Retry team',exact:true}).click();
 await team.getByLabel('Teammate email',{exact:true}).fill('new@fieldwork.dev');await team.getByLabel('Access level',{exact:true}).selectOption('viewer');
 await team.getByRole('button',{name:'Add teammate',exact:true}).click();await expect(team.getByRole('alert')).toContainText('Please retry');
 await expect(team.getByLabel('Teammate email',{exact:true})).toHaveValue('new@fieldwork.dev');
 await team.getByRole('button',{name:'Add teammate',exact:true}).click();await expect(team.getByRole('article',{name:'Team member new@fieldwork.dev'})).toBeVisible();
 await expect(team.getByLabel('Teammate email',{exact:true})).toHaveValue('');expect(adds).toBe(2);
});

test('owners deliberately update roles, confirm removals, and retain the last owner',async({page})=>{
 await mockTeam(page);const writes:string[]=[];
 await page.route('**/api/organizations/11/members/2',route=>{
  writes.push(route.request().method());
  return route.fulfill({contentType:'application/json',body:JSON.stringify(route.request().method()==='PATCH'?{...colleague,role:route.request().postDataJSON().role}:{ok:true})});
 });
 await page.goto('/settings');const team=page.getByRole('region',{name:'Studio team'});
 await expect(team.getByLabel(`Role for ${owner.email}`,{exact:true})).toBeDisabled();
 const person=team.getByRole('article',{name:`Team member ${colleague.email}`});
 await person.getByLabel(`Role for ${colleague.email}`,{exact:true}).selectOption('viewer');expect(writes).toEqual([]);
 await person.getByRole('button',{name:'Update role',exact:true}).click();await expect(team.getByRole('status')).toContainText('Access updated');
 await person.getByRole('button',{name:'Remove',exact:true}).click();await person.getByRole('button',{name:'Keep member',exact:true}).click();expect(writes).toEqual(['PATCH']);
 await person.getByRole('button',{name:'Remove',exact:true}).click();await person.getByRole('button',{name:'Remove member',exact:true}).click();await expect(person).toBeHidden();expect(writes).toEqual(['PATCH','DELETE']);
});

test('switching studios shows the selected team and viewer branding controls',async({page})=>{
 await mockTeam(page);await page.setViewportSize({width:375,height:900});await page.goto('/settings');
 const team=page.getByRole('region',{name:'Studio team'});await expect(team.getByRole('article',{name:`Team member ${colleague.email}`})).toBeVisible();
 await page.getByLabel('Organization',{exact:true}).selectOption('12');
 await expect(team.getByRole('heading',{name:'People at Second Studio'})).toBeVisible();
 await expect(team.getByRole('article',{name:`Team member ${colleague.email}`})).toBeHidden();await expect(team.getByLabel('Teammate email',{exact:true})).toBeHidden();
 await expect(page.getByLabel('Primary color',{exact:true})).toBeDisabled();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:'.playwright-mcp/studio-team-mobile.png',fullPage:true});
});

test('real team management grants viewer access, promotes editing, and revokes project access',async({browser,baseURL})=>{
 const studio=await browser.newContext(),teammate=await browser.newContext(),target=baseURL!,stamp=Date.now();
 async function post(path:string,data:unknown){const response=await studio.request.post(`${target}/api${path}`,{data});expect(response.ok()).toBeTruthy();return response.json();}
 try{
  await post('/auth/register',{name:'Team owner',email:`team-owner-${stamp}@brandstack.dev`,password:'password123'});
  const email=`team-member-${stamp}@brandstack.dev`;
  const registration=await teammate.request.post(`${target}/api/auth/register`,{data:{name:'Jordan',email,password:'password123'}});expect(registration.ok()).toBeTruthy();
  const org=await post('/organizations',{name:`Fieldwork team ${stamp}`}),project=await post('/projects',{name:'Shared studio work',org_id:org.id});
  const page=await studio.newPage();await page.goto(`${target}/settings`);const team=page.getByRole('region',{name:'Studio team'});
  await team.getByLabel('Teammate email',{exact:true}).fill(email);await team.getByLabel('Access level',{exact:true}).selectOption('viewer');await team.getByRole('button',{name:'Add teammate',exact:true}).click();
  const person=team.getByRole('article',{name:`Team member ${email}`});await expect(person).toBeVisible();
  const read=await teammate.request.get(`${target}/api/projects/${project.id}`);expect(read.ok()).toBeTruthy();expect((await read.json()).can_edit).toBe(false);
  await person.getByLabel(`Role for ${email}`,{exact:true}).selectOption('member');await person.getByRole('button',{name:'Update role',exact:true}).click();await expect(team.getByRole('status')).toContainText('Access updated');
  const edit=await teammate.request.put(`${target}/api/projects/${project.id}/brief`,{data:{content_markdown:'An edited studio brief.'}});expect(edit.ok()).toBeTruthy();
  await person.getByRole('button',{name:'Remove',exact:true}).click();await person.getByRole('button',{name:'Remove member',exact:true}).click();await expect(person).toBeHidden();
  expect((await teammate.request.get(`${target}/api/projects/${project.id}`)).status()).toBe(404);
 }finally{await studio.close();await teammate.close();}
});
