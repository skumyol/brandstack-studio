const test = require('node:test');
const assert = require('node:assert/strict');
const { StudioClient, serverAddress } = require('../client');
const origin = 'https://studio.example.com';
const response = (data, status = 200) => ({ ok: status < 400, status, json: async () => data });

test('site URL resolves /api and authenticated requests use bearer, never cookies or redirects', async () => {
    const calls = [];
    const client = new StudioClient({ allowedOrigins: [origin], fetch: async (url, options) => {
        calls.push({ url, options });
        if (url.endsWith('/health')) return response({ ok: true });
        if (url.endsWith('/auth/login')) return response({ access_token: 'secret', user: { id: 1 } });
        return response([]);
    } });
    assert.equal(await client.connect(origin + '/'), origin + '/api');
    await client.login('test@studio.dev', 'password'); await client.projects();
    assert.equal(calls[0].options.headers.Authorization, undefined);
    assert.equal(calls[1].options.headers.Authorization, undefined);
    assert.equal(calls[2].options.headers.Authorization, 'Bearer secret');
    assert.equal(calls[2].options.credentials, 'omit'); assert.equal(calls[2].options.redirect, 'error');
});
test('a direct API URL falls back after /api/health returns 404', async () => {
    const client = new StudioClient({ allowedOrigins: ['http://localhost:9876'], fetch: async url => response(url.includes('/api/') ? {} : { ok: true }, url.includes('/api/') ? 404 : 200) });
    assert.equal(await client.connect('http://localhost:9876'), 'http://localhost:9876');
});
test('unapproved origins and unsafe server URLs fail before credentials are transmitted', async () => {
    let calls = 0;
    const client = new StudioClient({ allowedOrigins: [origin], fetch: async () => { calls++; } });
    for (const url of ['http://studio.example.com', 'https://evil.example', 'https://user:pass@studio.example.com', origin + '?secret=yes', origin + '/%2e%2e', origin + '/bad\\path']) await assert.rejects(client.connect(url));
    assert.equal(calls, 0);
    assert.equal(serverAddress(origin + ':443/api/').base, origin + '/api');
});
test('expired bearer sessions are cleared and provider/server error bodies stay private', async () => {
    const client = new StudioClient({ allowedOrigins: [origin], fetch: async () => response({ detail: 'secret server stack' }, 401) });
    client.base = origin; client.token = 'expired';
    await assert.rejects(client.projects(), /session expired/); assert.equal(client.token, '');
    client.base = origin; client.token = 'valid'; client.fetch = async () => response({ detail: 'secret server stack' }, 500);
    await assert.rejects(client.projects(), error => !error.message.includes('secret'));
});
test('timed out and signed-out requests cannot restore a late response', async () => {
    const client = new StudioClient({ allowedOrigins: [origin], timeoutMs: 5, fetch: () => new Promise(() => {}) });
    client.base = origin; client.token = 'valid'; await assert.rejects(client.projects(), /timed out/);
    let finish; client.fetch = () => new Promise(resolve => { finish = resolve; });
    const pending = client.projects(); client.clear(); finish(response([{ id: 1 }]));
    await assert.rejects(pending, /connection changed/);
});
