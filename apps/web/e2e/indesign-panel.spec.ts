import { test, expect, Page } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(__dirname, '../../../packages/indesign-plugin');
const files = Object.fromEntries(['client', 'document', 'index', 'config', 'tests/host'].map(name => [name, fs.readFileSync(path.join(root, `${name}.js`), 'utf8')]));
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8').replace('<script src="index.js"></script>', '');
const css = fs.readFileSync(path.join(root, 'styles.css'), 'utf8');
const output = { id: 7, title: '安静的地方 / A quiet place', output_type: 'brand_story', status: 'approved', version: 2, content_markdown: '# A quiet place\n\nA neighbourhood hotel with room to pause. 安静的地方，让旅行慢下来。' };

async function openPanel(page: Page, options: { viewer?: boolean; failCopyBack?: boolean } = {}) {
  const sends: any[] = [];
  await page.route('**/indesign-panel/**', async (route: any) => {
    const request = route.request(), pathname = new URL(request.url()).pathname;
    if (pathname.endsWith('/styles.css')) return route.fulfill({ contentType: 'text/css', body: css });
    if (pathname === '/indesign-panel/') return route.fulfill({ contentType: 'text/html', body: html });
    let body: any = {}, status = 200;
    if (pathname.endsWith('/health')) body = { ok: true };
    else if (pathname.endsWith('/auth/login')) body = { access_token: 'panel-test', user: { id: 1, name: 'Studio designer' } };
    else {
      expect(request.headers().authorization).toBe('Bearer panel-test');
      if (pathname.endsWith('/projects')) body = [{ id: 1, name: 'Morrow House', can_edit: !options.viewer }];
      else if (pathname.endsWith('/outputs')) body = [output, { ...output, id: 8, title: '<img src=x onerror=alert(1)>', output_type: 'naming' }];
      else if (pathname.endsWith('/deck-json')) body = { style: { font: 'Georgia', accent: '#365b47' }, slides: [{ id: 's1', title: 'Morrow House', body: 'English / 中文' }] };
      else if (pathname.endsWith('/copy-back')) { sends.push(request.postDataJSON()); status = options.failCopyBack && sends.length === 1 ? 503 : 201; body = { id: 100, title: request.postDataJSON().title }; }
    }
    return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
  });
  await page.goto('/indesign-panel/');
  await page.evaluate(({ files }) => {
    const cache: any = {};
    const requireModule = (key: string): any => {
      key = key.replace(/^\.\//, '').replace(/\.js$/, '');
      if (!cache[key]) { const module = { exports: {} }; cache[key] = module; new Function('module', 'exports', 'require', files[key])(module, module.exports, requireModule); }
      return cache[key].exports;
    };
    const host = requireModule('tests/host').createHost();
    const original = host.app.documents.add(); original.pages.item(0).textFrames.add().contents = 'Private customer notes';
    const client = new (requireModule('client').StudioClient)({ fetch: window.fetch.bind(window), allowedOrigins: [location.origin] });
    const secure = new Map();
    const panel = requireModule('index').createPanel({ document, client, documents: requireModule('document').createDocumentService(host),
      secureStorage: { getItem: async (key: string) => { if (!secure.has(key)) throw new Error(); return secure.get(key); }, setItem: async (key: string, value: string) => secure.set(key, value), removeItem: async (key: string) => secure.delete(key) },
      settings: { getItem: () => location.origin + '/indesign-panel', setItem() {} }, decodeBytes: (value: any) => value });
    (window as any).panelHost = host;
    panel.start();
  }, { files });
  await page.getByLabel('Email', { exact: true }).fill('designer@example.com');
  await page.getByLabel('Password', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Connect and sign in' }).click();
  await expect(page.getByText('Studio designer', { exact: true })).toBeVisible();
  await page.getByLabel('Project', { exact: true }).selectOption('1');
  await expect(page.getByText(output.title, { exact: true })).toBeVisible();
  return sends;
}

test('customer panel imports checked bilingual copy and previews a separate review draft', async ({ page }) => {
  await page.setViewportSize({ width: 350, height: 1000 });
  const sends = await openPanel(page);
  await expect(page.locator('img')).toHaveCount(0);
  await page.getByRole('checkbox', { name: new RegExp(output.title) }).check();
  await page.getByRole('button', { name: 'Import selected copy', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Imported 1 output' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Imported 1 output' })).toBeInViewport();
  await page.getByRole('button', { name: 'Check document layout' }).click();
  await expect(page.getByText('No overset text frames.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Preview copy-back' }).click();
  await expect(page.getByLabel('Copy to send')).toHaveValue(/安静的地方/);
  await expect(page.getByLabel('Copy to send')).not.toHaveValue(/Private customer notes/);
  expect(sends).toHaveLength(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByLabel('Copy to send').scrollIntoViewIfNeeded();
  await page.screenshot({ path: '.playwright-mcp/indesign-panel-copy-back.png', fullPage: true });
  await page.getByRole('button', { name: 'Create review draft', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Created review draft' })).toBeVisible();
  expect(sends).toHaveLength(1); expect(sends[0].source_output_ids).toEqual([7]);
});

test('customer panel keeps a failed upload retryable without changing its idempotency key', async ({ page }) => {
  const sends = await openPanel(page, { failCopyBack: true });
  await page.getByRole('checkbox', { name: new RegExp(output.title) }).check();
  await page.getByRole('button', { name: 'Import selected copy', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Imported 1 output' })).toBeVisible();
  await page.getByRole('button', { name: 'Preview copy-back' }).click();
  await page.getByRole('button', { name: 'Create review draft', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'could not complete' })).toBeVisible();
  await expect(page.getByLabel('Copy to send')).toBeVisible();
  await page.getByRole('button', { name: 'Create review draft', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Created review draft' })).toBeVisible();
  expect(sends[0].request_id).toBe(sends[1].request_id);
});

test('the minimum-width panel keeps copy-back unavailable for a viewer', async ({ page }) => {
  await page.setViewportSize({ width: 300, height: 900 });
  await openPanel(page, { viewer: true });
  await expect(page.getByRole('button', { name: 'Preview copy-back' })).toBeDisabled();
  await expect(page.getByText(/View-only access/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
