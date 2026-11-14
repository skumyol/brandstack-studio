import { test, expect, Page } from '@playwright/test';

const TEST_EMAIL = `e2e-${Date.now()}@brandstack.dev`;
const TEST_PASSWORD = 'password123';

test.describe.serial('BrandStack E2E', () => {

async function login(page: Page) {
  await page.context().clearCookies();
  await page.goto('/login');
  await page.locator('input').nth(0).fill(TEST_EMAIL);
  await page.locator('input[type="password"]').fill(TEST_PASSWORD);
  for (let attempt = 0; attempt < 3; attempt++) {
    await page.getByRole('button', { name: 'Log in' }).click();
    try {
      await page.waitForURL('**/projects', { timeout: 5000 });
      return;
    } catch {
      if (attempt === 2) throw new Error('Login did not reach the projects page after 3 attempts');
    }
  }
}

test.describe('Authentication', () => {
  test('register creates account and redirects to projects', async ({ page }) => {
    await page.goto('/register');
    await page.locator('input').nth(0).fill('E2E Tester');
    await page.locator('input').nth(1).fill(TEST_EMAIL);
    await page.locator('input[type="password"]').fill(TEST_PASSWORD);
    await page.locator('button.studio-button').click();
    await page.waitForURL('**/projects', { timeout: 10000 });
    expect(page.url()).toContain('/projects');
  });

  test('login redirects to projects', async ({ page }) => {
    await login(page);
    expect(page.url()).toContain('/projects');
  });

  test('logout returns to login', async ({ page }) => {
    await login(page);
    await page.locator('button:has-text("Log out")').click();
    await page.waitForURL('**/login', { timeout: 10000 });
    expect(page.url()).toContain('/login');
  });
});

test.describe('Project Creation', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
  });

  test('create hotel project and open workspace', async ({ page }) => {
    await page.getByRole('button', { name: '+ New project' }).click();
    await page.locator('form').locator('input').first().fill(`E2E Hotel ${Date.now()}`);
    await page.getByRole('button', { name: 'Create', exact: true }).click();
    await page.waitForURL('**/projects/*', { timeout: 10000 });
    expect(page.url()).toMatch(/\/projects\/\d+$/);
  });

  test('project type selector shows operator for hotel', async ({ page }) => {
    await page.getByRole('button', { name: '+ New project' }).click();
    await page.locator('form').locator('select').first().selectOption('hotel');
    await expect(page.locator('label:has-text("Operator")')).toBeVisible();
  });

  test('project type selector hides operator for retail', async ({ page }) => {
    await page.getByRole('button', { name: '+ New project' }).click();
    await page.locator('form').locator('select').first().selectOption('retail');
    await expect(page.locator('label:has-text("Operator")')).not.toBeVisible();
  });
});

test.describe('Project Workspace', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await page.getByRole('button', { name: '+ New project' }).click();
    await page.locator('form').locator('input').first().fill(`E2E Workspace ${Date.now()}`);
    await page.getByRole('button', { name: 'Create', exact: true }).click();
    await page.waitForURL('**/projects/*', { timeout: 10000 });
  });

  test('workflow sidebar shows steps', async ({ page }) => {
    await expect(page.getByRole('button', { name: /Project Intake/ }).first()).toBeVisible({ timeout: 5000 });
  });

  test('chat panel shows guided suggestion', async ({ page }) => {
    await page.getByRole('button', { name: 'Chat', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Chat history' })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole('button', { name: /Turn what we know into a working project brief/ })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole('complementary', { name: 'Project workflow' }).getByRole('button', { name: '02 Context / Site Reading Upcoming', exact: true })).toBeVisible({ timeout: 5000 });
  });

  test('mobile workspace navigation exposes each panel', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await expect(page.getByRole('tab', { name: 'Work',exact:true })).toBeVisible();
    await page.getByRole('tab', { name: 'Sources',exact:true }).click();
    await expect(page.getByRole('button', { name: 'Upload source' })).toBeVisible();
    await page.getByRole('button', { name: /^workflow$/i }).click();
    await expect(page.getByRole('button', { name: /01 Project Intake Active/ })).toBeVisible();
  });

  test('deck preview button is visible', async ({ page }) => {
    await expect(page.locator('button:has-text("Preview deck")')).toBeVisible({ timeout: 5000 });
  });

  test('export buttons are visible', async ({ page }) => {
    await page.getByRole('tab',{name:/Outputs/}).click();
    await page.getByRole('button', { name: 'Export' }).click();
    await expect(page.getByRole('button', { name: 'Markdown', exact: true })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole('button', { name: 'Word' })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole('button', { name: 'Deck JSON', exact: true })).toBeVisible({ timeout: 5000 });
    await expect(page.getByRole('button', { name: 'InDesign script' })).toBeVisible({ timeout: 5000 });
  });

  test('export template and style selectors are visible', async ({ page }) => {
    await page.getByRole('tab',{name:/Outputs/}).click();
    await page.getByRole('button', { name: 'Export' }).click();
    const allSelects = page.locator('select');
    const count = await allSelects.count();
    let foundTemplate = false;
    let foundStyle = false;
    for (let i = 0; i < count; i++) {
      const sel = allSelects.nth(i);
      const opts = await sel.locator('option').allTextContents();
      if (opts.includes('Strategy deck')) foundTemplate = true;
      if (opts.includes('Editorial')) foundStyle = true;
    }
    expect(foundTemplate).toBeTruthy();
    expect(foundStyle).toBeTruthy();
  });
});
});
