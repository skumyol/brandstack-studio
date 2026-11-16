import { test, expect } from '@playwright/test';
import { mock } from './helpers/intelligence-mock';

test('phone project menu can switch between classic and chat-first views', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await mock(page);
  await page.goto('/projects/401');
  await page.getByRole('button', { name: 'Project actions', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Chat-first view', exact: true }).click();
  await expect(page.getByRole('tab', { name: 'Brief', exact: true })).toBeHidden();
  await page.getByRole('button', { name: 'Project actions', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Classic view', exact: true }).click();
  await expect(page.getByRole('tab', { name: 'Brief', exact: true })).toBeVisible();
});

test('project-panel tabs support keyboard selection and unique panel associations', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await mock(page);
  await page.goto('/projects/401?view=chat');
  const trigger = page.getByRole('button', { name: 'Project panel', exact: true });
  await trigger.click();
  const dialog = page.getByRole('dialog', { name: 'Project panel', exact: true });
  await dialog.getByRole('tab', { name: 'Overview', exact: true }).focus();
  await page.keyboard.press('ArrowRight');
  const decisions = dialog.getByRole('tab', { name: 'Confirmed decisions', exact: true });
  await expect(decisions).toBeFocused();
  await expect(decisions).toHaveAttribute('aria-selected', 'true');
  await expect(dialog.getByRole('tabpanel')).toContainText('No decisions or constraints yet.');
  const controls = await decisions.getAttribute('aria-controls');
  expect(await page.locator('[id]').evaluateAll((elements, id) => elements.filter(e => e.id === id).length, controls)).toBe(1);
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
});

for (const width of [375, 1440]) {
  test(`settings navigation keeps target headings below the sticky menu at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await mock(page);
    await page.route('**/api/organizations', route => route.fulfill({ json: [{ id: 11, name: 'Fieldwork Studio', slug: 'fieldwork' }] }));
    await page.goto('/settings');
    const nav = page.getByRole('navigation', { name: 'Settings sections' });
    for (const label of ['AI connections', 'AI team', 'Prompts', 'Team', 'Templates', 'Deck styles', 'Studio']) {
      const ids: Record<string, string> = { 'AI connections': 'provider-keys-title', 'AI team': 'agent-settings-title', Prompts: 'prompt-overrides-title', Team: 'team-section', Templates: 'templates-title', 'Deck styles': 'styles-title', Studio: 'branding-title' };
      if (width < 768) await nav.getByLabel('Settings section', { exact: true }).selectOption(ids[label]);
      else await nav.getByRole('link', { name: label, exact: true }).click();
      const target = page.locator(`#${ids[label]}`);
      await expect(target).toBeInViewport();
      const targetBox = (await target.boundingBox())!;
      const navBox = (await nav.boundingBox())!;
      expect(targetBox.y).toBeGreaterThanOrEqual(navBox.y + navBox.height);
    }
  });
}

test('sign-in header offers registration and the menu marks the current page', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 812 });
  await page.goto('/login');
  await expect(page.getByRole('navigation', { name: 'Studio entry' }).getByRole('link', { name: 'Register', exact: true })).toHaveAttribute('href', '/register');
  await expect(page.getByRole('navigation', { name: 'Studio entry' }).getByRole('link', { name: 'Register', exact: true })).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole('button', { name: 'Open menu' })).toBeInViewport({ ratio: 1 });
  await page.getByRole('button', { name: 'Open menu' }).click();
  await expect(page.getByRole('dialog').getByRole('link', { name: 'Log in', exact: true })).toHaveAttribute('aria-current', 'page');
});

test('settings hides organization-only destinations when no organization exists', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mock(page);
  await page.goto('/settings');
  const nav = page.getByRole('navigation', { name: 'Settings sections' });
  await expect(nav.getByRole('link', { name: 'AI team', exact: true })).toBeVisible();
  for (const label of ['Team', 'Templates', 'Deck styles']) await expect(nav.getByRole('link', { name: label, exact: true })).toHaveCount(0);
});


test('all project views remain reachable at the narrowest phone width', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 812 });
  await mock(page);
  await page.goto('/projects/401');
  const sources = page.getByRole('tab', { name: 'Sources', exact: true });
  await expect(sources).toBeInViewport({ ratio: 1 });
  await sources.click();
  await expect(page.getByRole('heading', { name: 'Source materials', exact: true })).toBeVisible();
  await page.getByRole('tab', { name: 'Work', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Brainstorm message', exact: true })).toBeVisible();
});

test('a selected settings destination stays visible when organization sections arrive late', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 900 });
  await mock(page);
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/organizations', async route => {
    await gate;
    await route.fulfill({ json: [{ id: 11, name: 'Fieldwork Studio', slug: 'fieldwork' }] });
  });
  await page.goto('/settings');
  await page.getByLabel('Settings section', { exact: true }).selectOption('provider-keys-title');
  const heading = page.getByRole('heading', { name: 'Provider keys', exact: true });
  await expect(heading).toBeInViewport();
  release();
  await expect(page.getByLabel('Organization', { exact: true })).toHaveValue('11');
  await expect(heading).toBeInViewport();
  await expect.poll(async () => (await heading.boundingBox())!.y).toBeLessThan(140);
});
