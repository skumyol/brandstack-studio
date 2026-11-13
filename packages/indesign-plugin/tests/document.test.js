const test = require('node:test');
const assert = require('node:assert/strict');
const { createDocumentService, readLink } = require('../document');
const { createHost } = require('./host');
const source = { server: 'https://studio.example.com/api', projectId: 7, projectName: 'Morrow' };
const output = (changes = {}) => ({ id: 1, title: '安静 / Quiet', content_markdown: '# Direction\n\nA quiet place. 安静的地方。', version: 1, ...changes });

test('selected imports append to the active document and preserve customer content and units', () => {
    const host = createHost(), first = host.app.documents.add(), active = host.app.documents.add();
    const existing = active.pages.item(0).textFrames.add(); existing.contents = 'Customer-owned copy';
    const service = createDocumentService(host), result = service.importOutputs([output()], source, { font: 'Georgia', accent: '#123456' });
    assert.equal(result.count, 1); assert.equal(first.pages.length, 1); assert.equal(active.pages.length, 2);
    assert.equal(existing.contents, 'Customer-owned copy'); assert.equal(active.viewPreferences.horizontalMeasurementUnits, 'mm');
    assert.equal(host.app.undoCalls[0].mode, 'entire');
    assert.deepEqual(active.colors.itemByName('BrandStack Accent').colorValue, [18, 52, 86]);
    assert.equal(service.previewCopyBack(source).content_markdown.includes('安静的地方'), true);
    assert.equal(service.previewCopyBack(source).content_markdown.includes('Customer-owned'), false);
});
test('long bilingual stories thread into continuation pages without duplicate copy-back text', () => {
    const host = createHost(), service = createDocumentService(host), text = '安静的酒店。'.repeat(120);
    service.importOutputs([output({ content_markdown: text })], source);
    const doc = host.app.activeDocument;
    assert.ok(doc.pages.length > 1); assert.equal(doc.stories.length, 2);
    assert.equal(service.previewCopyBack(source).content_markdown.split(text).length, 2);
    assert.equal(service.qa(source).some(row => row.level === 'error'), false);
});
test('updates leave local edits and imports from other origins or projects untouched', () => {
    const host = createHost(), service = createDocumentService(host);
    service.importOutputs([output()], source);
    const doc = host.app.activeDocument, body = doc.stories.rows.find(story => readLink(story)?.role === 'body');
    body.contents = 'Designer edit';
    const result = service.updateOutputs([output({ version: 2, content_markdown: 'Server edit' })], source);
    assert.equal(result.count, 0); assert.equal(body.contents, 'Designer edit'); assert.ok(result.warnings.length);
    assert.throws(() => service.previewCopyBack({ ...source, projectId: 8 }), /No imported copy/);
    assert.throws(() => service.previewCopyBack({ ...source, server: 'https://other.example/api' }), /No imported copy/);
});
test('unmodified linked copy updates to a newer source version and remains linked', () => {
    const host = createHost(), service = createDocumentService(host);
    service.importOutputs([output()], source);
    assert.equal(service.updateOutputs([output({ version: 2, content_markdown: 'New server copy' })], source).count, 1);
    const body = host.app.activeDocument.stories.rows.find(story => readLink(story)?.role === 'body');
    assert.equal(body.contents, 'New server copy'); assert.equal(readLink(body).version, 2);
});
test('failed imports remove their new pages and restore measurement preferences', () => {
    const host = createHost(), doc = host.app.documents.add(), service = createDocumentService(host);
    host.app.recomposeError = true;
    assert.throws(() => service.importOutputs([output()], source), /Cannot recompose/);
    assert.equal(doc.pages.length, 1); assert.equal(doc.textFrames.length, 0); assert.equal(doc.viewPreferences.rulerOrigin, 'page');
});
test('a project deck creates a separate document and reports missing-font substitution', () => {
    const host = createHost(), original = host.app.documents.add(), service = createDocumentService(host);
    const result = service.createDeck({ style: { font: 'NotInstalled' }, slides: [{ id: 's1', title: 'Hotel', body: '中文 / English' }] }, source);
    assert.equal(host.app.documents.length, 2); assert.equal(original.textFrames.length, 0); assert.ok(result.warnings[0].includes('unavailable'));
    assert.equal(host.app.activeDocument.documentPreferences.pageWidth, '1440pt');
});

test('failed updates restore both source text and link metadata', () => {
    const host = createHost(), service = createDocumentService(host);
    service.importOutputs([output()], source);
    const doc = host.app.activeDocument, before = doc.stories.rows.map(story => [story.contents, readLink(story)]);
    host.app.recomposeError = true;
    assert.throws(() => service.updateOutputs([output({ title: 'New title', content_markdown: 'Changed copy', version: 2 })], source), /Cannot recompose/);
    assert.deepEqual(doc.stories.rows.map(story => [story.contents, readLink(story)]), before);
    assert.equal(doc.viewPreferences.horizontalMeasurementUnits, 'mm');
});

test('copy-back includes edited titles and brand styling leaves unlinked customer paragraphs alone', () => {
    const host = createHost(), service = createDocumentService(host);
    service.importOutputs([output()], source);
    const doc = host.app.activeDocument, heading = doc.stories.rows.find(story => readLink(story)?.role === 'title');
    heading.contents = 'Customer revised heading';
    const unrelated = doc.pages.add().textFrames.add(); unrelated.contents = 'Unrelated';
    unrelated.parentStory.paragraphs.item(0).appliedParagraphStyle = 'Customer Body';
    service.applyStyles(source, { font: 'Arial', accent: '#abcdef' });
    assert.equal(unrelated.parentStory.paragraphs.item(0).appliedParagraphStyle, 'Customer Body');
    assert.match(service.previewCopyBack(source).content_markdown, /^## Customer revised heading/);
});
