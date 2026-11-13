const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createPanel } = require('../index');
const { StudioError } = require('../client');

class Element {
    constructor(tag = 'div') {
        this.tag = tag; this.value = ''; this.checked = false; this.disabled = false; this.children = []; this.events = {}; this.text = '';
        const classes = new Set(); this.classList = { toggle: (name, on) => on ? classes.add(name) : classes.delete(name), contains: name => classes.has(name) };
    }
    set textContent(value) { this.text = value; this.children = []; }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(''); }
    appendChild(child) { this.children.push(child); }
    addEventListener(name, fn) { (this.events[name] ||= []).push(fn); }
    querySelectorAll(tag) { return this.children.flatMap(child => [...(child.tag === tag ? [child] : []), ...child.querySelectorAll(tag)]); }
    async fire(event) { if (this.disabled) return; for (const fn of this.events[event] || []) await fn({ key: '', preventDefault() {} }); }
}
function fixture({ viewer = false } = {}) {
    const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8'), elements = {};
    for (const [, tag, id] of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g)) elements[id] = new Element(tag);
    for (const id of ['mainPanel', 'qaReport', 'copyBackPreview']) elements[id].classList.toggle('hidden', true);
    const document = { getElementById: id => { assert.ok(elements[id], id); return elements[id]; }, createElement: tag => new Element(tag) };
    const calls = [], stored = [], sourceOutputs = [{ id: 1, title: 'Story', output_type: 'brand_story', status: 'approved', version: 2 }, { id: 2, title: '<img onerror=attack()> / 中文', output_type: 'naming', status: 'draft', version: 1 }];
    const client = {
        base: 'https://studio.example/api', token: 'test-token',
        clear() { this.token = ''; },
        async connect(value) { calls.push(['connect', value]); },
        async login(email, password) { calls.push(['login', email, password]); this.token = 'test-token'; return { name: 'Designer' }; },
        async projects() { return [{ id: 1, name: 'Morrow', can_edit: !viewer }, { id: 2, name: 'Other', can_edit: true }]; },
        async outputs(id) { return id === 1 ? sourceOutputs : []; },
        async deck() { return { style: { font: 'Georgia' } }; },
        async copyBack(id, value) { calls.push(['send', id, { ...value }]); return { id: 100, title: value.title }; },
    };
    const documents = {
        importOutputs(outputs, source) { calls.push(['import', outputs, source]); return { count: outputs.length, warnings: [] }; },
        updateOutputs() { return { count: 1, warnings: [] }; }, createDeck() { return { count: 3, warnings: [] }; }, applyStyles() { return { count: 2, warnings: [] }; },
        qa() { return [{ level: 'success', text: 'No overset text frames.' }]; },
        previewCopyBack() { return { request_id: 'indesign-request-00001', title: 'Edited copy', content_markdown: 'English / 中文', source_document: 'Test.indd', source_output_ids: [1] }; },
    };
    const secureStorage = { async getItem() { throw new Error('Missing'); }, async setItem(key, value) { stored.push([key, value]); }, async removeItem() { stored.length = 0; } };
    const settings = { getItem() { return null; }, setItem(key, value) { assert.equal(key, 'brandstack.server'); assert.ok(!value.includes('test-token')); } };
    const panel = createPanel({ document, client, documents, secureStorage, settings, decodeBytes: value => String(value) });
    async function signIn() {
        await panel.start(); elements.email.value = 'designer@example.com'; elements.password.value = 'private'; await elements.btnLogin.fire('click');
        elements.projectSelect.value = '1'; await elements.projectSelect.fire('change');
    }
    return { panel, client, document, elements, calls, stored, secureStorage, signIn };
}

test('the actual sign-in and import buttons invoke their actions and use only checked outputs', async () => {
    const f = fixture(); await f.signIn();
    assert.equal(f.elements.mainPanel.classList.contains('hidden'), false);
    assert.equal(f.elements.password.value, ''); assert.equal(f.stored.length, 0);
    const checkboxes = f.elements.outputList.querySelectorAll('input');
    checkboxes[1].checked = true; await checkboxes[1].fire('change');
    await Promise.all([f.elements.btnImport.fire('click'), f.elements.btnImport.fire('click')]);
    const imports = f.calls.filter(call => call[0] === 'import');
    assert.equal(imports.length, 1); assert.deepEqual(imports[0][1].map(row => row.id), [2]);
    assert.equal(f.elements.outputList.textContent.includes('<img onerror=attack()>'), true);
    assert.equal(f.elements.outputList.querySelectorAll('img').length, 0);
});
test('project changes clear selections and never retain the previous project outputs', async () => {
    const f = fixture(); await f.signIn();
    const input = f.elements.outputList.querySelectorAll('input')[0]; input.checked = true; await input.fire('change');
    f.elements.projectSelect.value = '2'; await f.elements.projectSelect.fire('change');
    assert.equal(f.elements.selectionCount.textContent, '0 selected'); assert.equal(f.elements.btnImport.disabled, true);
    assert.match(f.elements.outputList.textContent, /No outputs yet/);
});
test('copy-back is previewed before sending and retries reuse its request ID', async () => {
    const f = fixture(); await f.signIn(); let attempts = 0;
    f.client.copyBack = async (id, preview) => { f.calls.push(['send', id, { ...preview }]); if (!attempts++) throw new Error('Connection dropped'); return { title: preview.title }; };
    await f.elements.btnPreviewBack.fire('click'); assert.equal(f.calls.some(call => call[0] === 'send'), false);
    assert.equal(f.elements.reviewCopy.value, 'English / 中文');
    await f.elements.btnSendBack.fire('click'); assert.equal(f.elements.copyBackPreview.classList.contains('hidden'), false);
    await f.elements.btnSendBack.fire('click');
    const sent = f.calls.filter(call => call[0] === 'send'); assert.equal(sent[0][2].request_id, sent[1][2].request_id);
    assert.equal(f.elements.copyBackPreview.classList.contains('hidden'), true);
});
test('viewers can import but cannot preview or send copy back', async () => {
    const f = fixture({ viewer: true }); await f.signIn();
    assert.equal(f.elements.btnPreviewBack.disabled, true); assert.match(f.elements.projectAccess.textContent, /View-only/);
    await f.elements.btnPreviewBack.fire('click'); assert.equal(f.elements.copyBackPreview.classList.contains('hidden'), true);
});
test('expired sessions clear the panel and secure saved credentials', async () => {
    const f = fixture(); await f.signIn(); f.stored.push(['saved', 'token']);
    f.client.projects = async () => { throw new StudioError('Expired', 401); };
    await f.elements.btnRefresh.fire('click');
    assert.equal(f.client.token, ''); assert.equal(f.stored.length, 0); assert.equal(f.elements.mainPanel.classList.contains('hidden'), true);
    assert.match(f.elements.loginStatus.textContent, /session expired/);
});
test('remembered sessions save only a token in secure storage and sign-out removes it', async () => {
    const f = fixture(); await f.panel.start(); f.elements.rememberSession.checked = true;
    f.elements.email.value = 'designer@example.com'; f.elements.password.value = 'private';
    await f.elements.btnLogin.fire('click');
    assert.equal(f.stored.length, 1); assert.ok(!f.stored[0][1].includes('private'));
    await f.elements.btnLogout.fire('click'); assert.equal(f.stored.length, 0); assert.equal(f.client.token, '');
});
test('a secure-storage failure leaves a useful signed-in session and shows the limitation', async () => {
    const f = fixture(); await f.panel.start(); f.elements.rememberSession.checked = true;
    f.secureStorage.setItem = async () => { throw new Error('Storage unavailable'); };
    f.elements.email.value = 'designer@example.com'; f.elements.password.value = 'private';
    await f.elements.btnLogin.fire('click');
    assert.equal(f.elements.mainPanel.classList.contains('hidden'), false); assert.match(f.elements.actionStatus.textContent, /secure session storage is unavailable/);
});

test('the HTML entry script boots with UXP globals and registers the manifest panel lifecycle', () => {
    const vm = require('node:vm'), f = fixture(), callbacks = {}, registrations = [];
    const document = { ...f.document, addEventListener(name, callback) { callbacks[name] = callback; } };
    const requireModule = name => name === 'uxp'
        ? { storage: { secureStorage: f.secureStorage }, entrypoints: { setup(value) { registrations.push(value); } } }
        : name === 'indesign' ? require('./host').createHost() : require(path.join(__dirname, '..', name));
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../index.js'), 'utf8'), {
        require: requireModule, document, localStorage: { getItem() { return null; } }, TextDecoder,
        fetch: async () => { throw new Error('No network needed'); },
    });
    callbacks.DOMContentLoaded();
    assert.equal(typeof registrations[0].panels.brandstackPanel.show, 'function');
    assert.equal(typeof registrations[0].plugin.destroy, 'function');
});
