import { test, expect, Page } from '@playwright/test';

const orgs = [
  {id:11,name:'Harbour Studio',slug:'harbour',created_at:'2026-01-01',primary_color:'#112233',secondary_color:'#ddeeff',portal_welcome_message:'Welcome to Harbour'},
  {id:22,name:'Garden Studio',slug:'garden',created_at:'2026-01-01',primary_color:'#445566',secondary_color:'#aabbcc',portal_welcome_message:'Welcome to Garden'},
];
const existingKey={id:5,provider:'openai',label:'QA provider',default_model:'gpt-4.1',is_default:true};

async function mockAccount(page: Page) {
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
    let body: unknown=[];
    if(path==='/organizations') body=orgs;
    if(path==='/provider-keys') body=[existingKey];
    if(path==='/models') body=[{provider:'openrouter',model:'qa/model',label:'QA model',good_for:[]}];
    if(path==='/projects/dashboard/stats') body={total_projects:0,total_outputs:0,total_messages:0,total_critiques:0,projects_by_type:{},projects:[]};
    if(path.startsWith('/auth/')) body={ok:true};
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  });
}

test.beforeEach(async ({page})=>{await mockAccount(page);});

// Regression: QA-007 — account forms had prefilled credentials, unlabeled fields, and duplicate submissions.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
for(const mode of ['login','register']) {
  const submitName=mode==='login' ? 'Log in' : 'Create account';
  test(`${mode} starts with blank accessible credentials and validates email before submitting`,async ({page})=>{
    let requests=0;
    page.on('request',request=>{if(request.url().endsWith(`/api/auth/${mode}`))requests++;});
    await page.goto(`/${mode}`,{waitUntil:'domcontentloaded'});
    await expect(page.getByRole('button',{name:submitName,exact:true})).toBeEnabled();
    await expect(page.getByLabel('Email',{exact:true})).toHaveValue('');
    await expect(page.getByLabel('Password',{exact:true})).toHaveValue('');
    await page.getByLabel('Email',{exact:true}).fill('invalid-email');
    await page.getByLabel('Password',{exact:true}).fill('qa-password-123');
    await page.getByRole('button',{name:submitName,exact:true}).click();
    expect(await page.getByLabel('Email',{exact:true}).evaluate((input: HTMLInputElement)=>input.validity.typeMismatch)).toBe(true);
    expect(requests).toBe(0);
    if(mode==='register') {
      await page.getByLabel('Email',{exact:true}).fill('qa@example.test');
      await page.getByLabel('Password',{exact:true}).fill('short');
      await page.getByRole('button',{name:submitName,exact:true}).click();
      expect(await page.getByLabel('Password',{exact:true}).evaluate((input: HTMLInputElement)=>input.validity.tooShort)).toBe(true);
      expect(requests).toBe(0);
    }
  });

  test(`${mode} prevents duplicate requests and preserves credentials after a retryable failure`,async ({page},testInfo)=>{
    let release!:()=>void;
    const gate=new Promise<void>(resolve=>{release=resolve;});
    const requests: any[]=[];
    const errors: string[]=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route(`**/api/auth/${mode}`,async route=>{
      requests.push(route.request().postDataJSON());
      await gate;
      await route.fulfill({status:requests.length===1 ? 503 : 200,contentType:'application/json',body:requests.length===1 ? '{"detail":"Account service unavailable"}' : '{"ok":true}'});
    });
    await page.goto(`/${mode}`,{waitUntil:'domcontentloaded'});
    await expect(page.getByRole('button',{name:submitName,exact:true})).toBeEnabled();
    if(mode==='register') await page.getByLabel('Name',{exact:true}).fill('QA Strategist');
    await page.getByLabel('Email',{exact:true}).fill('qa@example.test');
    await page.getByLabel('Password',{exact:true}).fill('qa-password-123');
    await page.getByRole('button',{name:submitName,exact:true}).click();
    await expect.poll(()=>requests.length).toBe(1);
    await expect(page.getByRole('button',{name:mode==='login' ? 'Logging in…' : 'Creating account…',exact:true})).toBeDisabled();
    await page.locator('form').evaluate(form=>form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true})));
    release();
    await expect(page.getByRole('main').getByRole('alert')).toContainText('Account service unavailable');
    expect(requests).toHaveLength(1);
    await expect(page.getByLabel('Email',{exact:true})).toHaveValue('qa@example.test');
    await expect(page.getByLabel('Password',{exact:true})).toHaveValue('qa-password-123');
    await page.screenshot({path:testInfo.outputPath(`auth-${mode}-after.png`)});
    await page.getByRole('button',{name:submitName,exact:true}).click();
    await expect(page).toHaveURL(/\/projects$/);
    expect(requests).toHaveLength(2);
    expect(errors).toEqual([]);
  });
}

// Regression: QA-008 — failed logout redirected to login despite an uncleared session.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('failed logout keeps the current page, reports failure, and permits retry',async ({page},testInfo)=>{
  let attempts=0;
  await page.route('**/api/auth/logout',route=>{
    attempts++;
    return route.fulfill({status:attempts===1 ? 503 : 200,contentType:'application/json',body:attempts===1 ? '{"detail":"Logout service unavailable"}' : '{"ok":true}'});
  });
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('11');
  await page.getByRole('button',{name:'Log out',exact:true}).click();
  await expect(page.getByRole('main').getByRole('alert')).toContainText('Could not log out. Logout service unavailable');
  await expect(page).toHaveURL(/\/settings$/);
  await page.screenshot({path:testInfo.outputPath('logout-failure-after.png')});
  await page.getByRole('button',{name:'Log out',exact:true}).click();
  await expect(page).toHaveURL(/\/login$/);
  expect(attempts).toBe(2);
});

// Regression: QA-009 — changing organization submitted the previous organization's branding.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('branding uses the selected organization and preserves separate unsaved drafts',async ({page},testInfo)=>{
  let saved: any;
  await page.route('**/api/organizations/22/branding',route=>{
    saved=route.request().postDataJSON();
    return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({...orgs[1],...saved})});
  });
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('11');
  await page.getByLabel('Welcome message',{exact:true}).fill('Harbour draft');
  await page.getByLabel('Organization',{exact:true}).selectOption('22');
  await expect(page.getByLabel('Primary color',{exact:true})).toHaveValue('#445566');
  await expect(page.getByLabel('Secondary color',{exact:true})).toHaveValue('#aabbcc');
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Welcome to Garden');
  await page.getByLabel('Welcome message',{exact:true}).fill('Garden draft');
  await page.getByLabel('Organization',{exact:true}).selectOption('11');
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Harbour draft');
  await page.getByLabel('Organization',{exact:true}).selectOption('22');
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Garden draft');
  await page.getByRole('button',{name:'Save branding',exact:true}).click();
  await expect(page.getByText('Branding saved.',{exact:true})).toBeVisible();
  expect(saved).toEqual({primary_color:'#445566',secondary_color:'#aabbcc',portal_welcome_message:'Garden draft'});
  await page.screenshot({path:testInfo.outputPath('settings-branding-after.png')});
});

test('a late branding response updates only the submitted organization',async ({page})=>{
  let release!:()=>void;
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let requests=0;
  await page.route('**/api/organizations/11/branding',async route=>{
    requests++;
    const saved=route.request().postDataJSON();
    await gate;
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({...orgs[0],...saved})});
  });
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('11');
  await page.getByLabel('Welcome message',{exact:true}).fill('Saved Harbour');
  await page.getByRole('button',{name:'Save branding',exact:true}).click();
  await expect.poll(()=>requests).toBe(1);
  await page.getByLabel('Organization',{exact:true}).selectOption('22');
  await page.getByLabel('Welcome message',{exact:true}).fill('Unsaved Garden');
  release();
  await expect(page.getByRole('button',{name:'Save branding',exact:true})).toBeEnabled();
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Unsaved Garden');
  await expect(page.getByText('Branding saved.',{exact:true})).toBeHidden();
  await page.getByLabel('Organization',{exact:true}).selectOption('11');
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Saved Harbour');
});

test('failed branding saves keep edits and can retry',async ({page})=>{
  let attempts=0;
  await page.route('**/api/organizations/11/branding',route=>{
    attempts++;
    return route.fulfill({status:attempts===1 ? 403 : 200,contentType:'application/json',body:attempts===1 ? '{"detail":"Branding permission denied"}' : JSON.stringify({...orgs[0],...route.request().postDataJSON()})});
  });
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('11');
  await page.getByLabel('Welcome message',{exact:true}).fill('Preserved welcome');
  await page.getByRole('button',{name:'Save branding',exact:true}).click();
  await expect(page.getByRole('region',{name:'Client portal branding'}).getByRole('alert')).toContainText('Branding permission denied');
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Preserved welcome');
  await page.getByRole('button',{name:'Save branding',exact:true}).click();
  await expect(page.getByText('Branding saved.',{exact:true})).toBeVisible();
});

// Regression: QA-010 — provider operations failed silently and reset unrelated branding drafts.
// Found by /qa on 2026-10-29. Report: docs/qa-audit-2026-10-29.md
test('provider save reports errors, preserves retry input, and retains branding selection',async ({page},testInfo)=>{
  let attempts=0;
  let saved: any;
  const errors: string[]=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/api/provider-keys',route=>{
    if(route.request().method()!=='POST') return route.fallback();
    attempts++;
    saved=route.request().postDataJSON();
    return route.fulfill({status:attempts===1 ? 503 : 200,contentType:'application/json',body:attempts===1 ? '{"detail":"Provider save unavailable"}' : JSON.stringify({id:6,...saved})});
  });
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('11');
  await page.getByLabel('Organization',{exact:true}).selectOption('22');
  await page.getByLabel('Welcome message',{exact:true}).fill('Garden pending draft');
  await page.getByRole('button',{name:'+ Add Provider Key',exact:true}).click();
  await expect(page.getByLabel('Use as default provider')).not.toBeChecked();
  await page.getByLabel('API key',{exact:true}).fill('qa-placeholder-key');
  await page.getByRole('button',{name:'Save Key',exact:true}).click();
  await expect(page.getByRole('region',{name:'Provider keys'}).getByRole('alert')).toContainText('Provider save unavailable');
  await expect(page.getByLabel('API key',{exact:true})).toHaveValue('qa-placeholder-key');
  await page.screenshot({path:testInfo.outputPath('provider-failure-after.png')});
  await page.getByRole('button',{name:'Save Key',exact:true}).click();
  await expect(page.getByText('Provider key saved.',{exact:true})).toBeVisible();
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('22');
  await expect(page.getByLabel('Welcome message',{exact:true})).toHaveValue('Garden pending draft');
  await expect(page.getByRole('article',{name:'QA provider'})).toContainText('Default');
  expect(saved.is_default).toBe(false);
  expect(errors).toEqual([]);
});

test('provider removal reports errors and leaves the key available for retry',async ({page})=>{
  let attempts=0;
  await page.route('**/api/provider-keys/5',route=>{
    attempts++;
    return route.fulfill({status:attempts===1 ? 503 : 200,contentType:'application/json',body:attempts===1 ? '{"detail":"Provider removal unavailable"}' : '{"ok":true}'});
  });
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  const key=page.getByRole('article',{name:'QA provider'});
  await key.getByRole('button',{name:'Remove QA provider',exact:true}).click();
  await expect(page.getByRole('region',{name:'Provider keys'}).getByRole('alert')).toContainText('Provider removal unavailable');
  await expect(key).toBeVisible();
  await key.getByRole('button',{name:'Remove QA provider',exact:true}).click();
  await expect(key).toBeHidden();
  await expect(page.getByText('Provider key removed.',{exact:true})).toBeVisible();
});

test('a provider-list failure does not hide organizations or falsely claim mock mode',async ({page})=>{
  let failing=true;
  await page.route('**/api/provider-keys',route=>failing ? route.fulfill({status:503,contentType:'application/json',body:'{"detail":"Provider list unavailable"}'}) : route.fallback());
  await page.goto('/settings',{waitUntil:'domcontentloaded'});
  await expect(page.getByLabel('Organization',{exact:true})).toHaveValue('11');
  await expect(page.getByRole('region',{name:'Provider keys'}).getByRole('alert')).toContainText('Provider list unavailable');
  await expect(page.getByText(/No provider keys configured/)).toBeHidden();
  failing=false;
  await page.getByRole('button',{name:'Retry loading provider keys',exact:true}).click();
  await expect(page.getByRole('article',{name:'QA provider'})).toBeVisible();
});
