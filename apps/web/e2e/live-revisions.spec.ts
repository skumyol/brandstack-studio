import { test, expect, Page } from '@playwright/test';

async function stubWebSocket(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { WebSocket: unknown; __ws?: Record<string, unknown> };
    const Real = w.WebSocket as new (url: string, protocols?: string | string[]) => WebSocket;
    function WrappedWS(this: Record<string, unknown>, url: string, protocols?: string | string[]) {
      if (String(url).includes('/presentation/')) {
        const self = this;
        self.url = url;
        self.readyState = 1;
        self.sent = [] as unknown[];
        w.__ws = self;
        self.send = (d: string) => (self.sent as unknown[]).push(JSON.parse(d));
        self.close = () => { self.readyState = 3; };
        self.addEventListener = () => {};
        self.removeEventListener = () => {};
        self.dispatchEvent = () => true;
        self.deliver = (m: unknown) => (self.onmessage as ((e: { data: string }) => void) | null)?.({ data: JSON.stringify(m) });
        setTimeout(() => (self.onopen as ((e: unknown) => void) | null)?.({}), 0);
        return self;
      }
      return protocols ? new Real(url, protocols) : new Real(url);
    }
    Object.assign(WrappedWS, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
    Object.defineProperty(w, 'WebSocket', { value: WrappedWS, configurable: true, writable: true });
  });
}

const deliver = (page: Page, msg: Record<string, unknown>) => page.evaluate(m => ((window as unknown as {__ws:{deliver:(x:unknown)=>void}}).__ws.deliver(m)), msg);
const sentMessages = (page: Page) => page.evaluate(() => (window as unknown as {__ws:{sent:unknown[]}}).__ws.sent);

const reviewed = [
  { id: 501, project_id: 401, title: 'Direction one', output_type: 'positioning', content_markdown: 'Original direction content', status: 'reviewed', version: 1, agent_id: 'x', model_id: 'mock' },
];

async function mockPresenter(page: Page, captured: { reviseBody?: Record<string, unknown> } = {}) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    const method = route.request().method();
    let body: unknown = [];
    if (path === '/auth/me') body = { id: 1, email: 'qa@x.dev' };
    else if (path === '/projects/401/outputs') body = reviewed;
    else if (path === '/projects/401/presentation/start') body = { room_id: 'room1' };
    else if (path === '/presentation/room1/revise' && method === 'POST') { captured.reviseBody = route.request().postDataJSON(); body = { ok: true, output_id: 501, content: 'Revised direction content' }; }
    else if (path === '/presentation/room1/end') body = { ok: true };
    else if (path === '/projects/401/client-access') body = [];
    else if (path === '/projects/401') body = { id: 401, name: 'QA Hotel', project_type: 'hotel', market: 'Singapore', client_name: 'QA', stage: 'strategy', status: 'active' };
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
}

async function mockClient(page: Page) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, '');
    let body: unknown = [];
    if (path === '/client/tok123/presentation') body = [{ id: 1, output_document_id: 501, title: 'Direction one', content: 'Original direction content' }];
    else if (path === '/client/tok123') body = { view: { branding: { primary_color: '#000', secondary_color: '#fff', portal_welcome_message: 'Welcome' } } };
    else return route.continue();
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
}

test('presenter sees client request, generates and applies AI revision', async ({ page }) => {
  const captured: { reviseBody?: Record<string, unknown> } = {};
  await stubWebSocket(page);
  await mockPresenter(page, captured);
  await page.goto('/projects/401/present');
  await page.getByRole('button', { name: 'Start live session' }).click();
  await expect(page.getByText(/Connected/)).toBeVisible();
  await deliver(page, { type: 'revision_request', token: 'tok123', output_id: 501, instruction: 'Make it warmer' });
  await expect(page.getByText('A client suggested a change. Review it below the slide.')).toBeVisible();
  await expect(page.getByText('Make it warmer')).toBeVisible();
  await page.getByRole('button', { name: 'Revise with AI' }).click();
  await expect.poll(() => captured.reviseBody).toEqual({ output_id: 501, instruction: 'Make it warmer', slide_index: 0 });
  await deliver(page, { type: 'revision_ready', output_id: 501, slide_index: 0, content: 'Revised direction content' });
  await expect(page.getByText('Proposed revision')).toBeVisible();
  await expect(page.getByText('Revised direction content')).toBeVisible();
  await page.getByRole('button', { name: 'Apply to the room' }).click();
  await expect.poll(async () => (await sentMessages(page)).some(m => (m as {type:string}).type === 'revision_approved')).toBe(true);
  await deliver(page, { type: 'revision_applied', output_id: 501, content: 'Revised direction content' });
  await expect(page.getByText('The revision is live for everyone in the room.')).toBeVisible();
  await expect(page.locator('section').getByText('Revised direction content')).toBeVisible();
  await expect(page.getByText('Make it warmer')).not.toBeVisible();
});

test('presenter can request an AI revision directly on the current direction', async ({ page }) => {
  const captured: { reviseBody?: Record<string, unknown> } = {};
  await stubWebSocket(page);
  await mockPresenter(page, captured);
  await page.goto('/projects/401/present');
  await page.getByRole('button', { name: 'Start live session' }).click();
  await expect(page.getByText(/Connected/)).toBeVisible();
  await page.getByLabel('Revision instruction').fill('Tighten the copy');
  await page.getByRole('button', { name: 'Revise', exact: true }).click();
  await expect.poll(() => captured.reviseBody).toEqual({ output_id: 501, instruction: 'Tighten the copy', slide_index: 0 });
});

test('client suggestion sends revision_request and applied revision updates content', async ({ page }) => {
  await stubWebSocket(page);
  await mockClient(page);
  await page.goto('/client/tok123/live?room=room1');
  await expect(page.getByText('Original direction content')).toBeVisible();
  await page.locator('#live-revision').fill('Softer tone please');
  await page.getByRole('button', { name: 'Send suggestion' }).click();
  await expect.poll(async () => (await sentMessages(page)).some(m => JSON.stringify(m) === JSON.stringify({ type: 'revision_request', output_id: 501, instruction: 'Softer tone please' }))).toBe(true);
  await expect(page.getByText('Your suggestion was sent to the presenter.')).toBeVisible();
  await deliver(page, { type: 'revision_applied', output_id: 501, content: 'Revised direction content' });
  await expect(page.getByText('Revised direction content')).toBeVisible();
  await expect(page.getByText('The presenter updated a shared direction.')).toBeVisible();
});
