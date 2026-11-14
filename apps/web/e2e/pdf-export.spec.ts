import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';

for (const width of [375, 1440]) {
  test(`PDF export downloads a real document and guards pending requests at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    const account = await page.request.post('/api/auth/register', { data: { name: 'PDF delivery QA', email: `pdf-${width}-${Date.now()}@brandstack.dev`, password: 'password123' } });
    expect(account.ok()).toBeTruthy();
    const created = await page.request.post('/api/projects', { data: { name: 'PDF delivery / 港畔', project_type: 'hotel' } });
    expect(created.ok()).toBeTruthy();
    const project = await created.json();
    const saved = await page.request.post(`/api/projects/${project.id}/outputs`, { data: { title: 'A local welcome / 鄰里', output_type: 'positioning', content_markdown: '# The promise\n\nAn independent house for curious travellers.\n\n繁體中文：鄰里與旅客相遇。\n\n简体中文：让旅客发现本地生活。' } });
    expect(saved.ok()).toBeTruthy();
    let release!: () => void;
    const gate = new Promise<void>(resolve => { release = resolve; });
    let requests = 0;
    await page.route(`**/api/projects/${project.id}/exports/pdf?*`, async route => {
      requests++;
      await gate;
      await route.continue();
    });
    await page.goto(`/projects/${project.id}`);
    await page.getByRole('tab', { name: /Outputs/ }).click();
    await page.getByRole('button', { name: 'Export', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Export project' });
    await expect(dialog).toContainText('including private drafts');
    await expect(dialog).toContainText('PDF, Word, and Markdown include the full written strategy');
    const download = page.waitForEvent('download');
    await dialog.getByRole('button', { name: 'PDF', exact: true }).click();
    const pending = dialog.getByRole('button', { name: 'Preparing PDF…', exact: true });
    await expect(pending).toBeDisabled();
    await expect.poll(() => requests).toBe(1);
    await pending.evaluate(element => element.dispatchEvent(new MouseEvent('click', { bubbles: true })));
    expect(requests).toBe(1);
    release();
    const file = await download;
    expect(file.suggestedFilename()).toBe('brandstack_export.pdf');
    const path = testInfo.outputPath(`strategy-${width}.pdf`);
    await file.saveAs(path);
    const data = await readFile(path);
    expect(data.subarray(0, 5).toString()).toBe('%PDF-');
    expect(data.byteLength).toBeGreaterThan(10000);
    await expect(dialog.getByRole('button', { name: 'PDF', exact: true })).toBeEnabled();
    await expect(dialog).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: testInfo.outputPath(`pdf-export-${width}.png`) });
  });
}
