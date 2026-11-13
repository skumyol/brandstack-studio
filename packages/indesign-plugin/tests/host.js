// Behavioral host double: threaded stories, overflow, labels, active documents and page removal.
class Collection {
    constructor(add) { this.rows = []; this.addItem = add; }
    get length() { return this.rows.length; }
    item(index) { return this.rows[index < 0 ? this.rows.length + index : index]; }
    itemByName(name) { return this.rows.find(row => row.name === name) || { isValid: false }; }
    add(props = {}) { const row = this.addItem ? this.addItem(props) : { ...props, isValid: true }; if (!this.rows.includes(row)) this.rows.push(row); return row; }
}
function createHost() {
    const app = { documents: new Collection(), fonts: new Collection(), undoCalls: [], recomposeError: false };
    app.fonts.rows = ['Georgia', 'Arial Unicode MS', 'Arial'].map(name => ({ name, isValid: true, status: 1 }));
    app.doScript = (fn, language, args, mode, name) => { app.undoCalls.push({ mode, name }); return fn(); };
    function document() {
        const doc = { name: 'Customer.indd', isValid: true, viewPreferences: { horizontalMeasurementUnits: 'mm', verticalMeasurementUnits: 'mm', rulerOrigin: 'page' }, documentPreferences: {}, stories: new Collection(), textFrames: new Collection(), colors: new Collection(), paragraphStyles: new Collection(), fonts: app.fonts };
        doc.recompose = () => { if (app.recomposeError) throw new Error('Cannot recompose'); };
        doc.close = () => { doc.isValid = false; app.documents.rows = app.documents.rows.filter(d => d !== doc); app.activeDocument = app.documents.item(-1); };
        doc.pages = new Collection(() => {
            const page = { isValid: true, bounds: [0, 0, 800, 600] };
            page.textFrames = new Collection(() => {
                const labels = {}, paragraphs = [];
                const story = { text: '', textContainers: [], tables: new Collection(), insertLabel: (key, value) => { labels[key] = value; }, extractLabel: key => labels[key] || '' };
                Object.defineProperties(story, {
                    contents: { get: () => story.text, set: value => { story.text = String(value); paragraphs.length = 0; story.text.split('\r').forEach(() => paragraphs.push({})); } },
                    paragraphs: { get: () => ({ length: paragraphs.length, item: i => paragraphs[i] }) },
                    overflows: { get: () => story.text.length > story.textContainers.length * 180 },
                });
                const frame = { isValid: true, parentStory: story, paragraphs: story.paragraphs };
                Object.defineProperties(frame, {
                    contents: { get: () => frame.parentStory.contents, set: value => { frame.parentStory.contents = value; } },
                    overflows: { get: () => frame.parentStory.overflows },
                    nextTextFrame: { set: next => { const old = next.parentStory; doc.stories.rows = doc.stories.rows.filter(s => s !== old); next.parentStory = frame.parentStory; frame.parentStory.textContainers.push(next); } },
                });
                story.textContainers.push(frame); doc.stories.rows.push(story); doc.textFrames.rows.push(frame); return frame;
            });
            page.remove = () => { page.isValid = false; doc.pages.rows = doc.pages.rows.filter(p => p !== page); for (const frame of page.textFrames.rows) { doc.textFrames.rows = doc.textFrames.rows.filter(f => f !== frame); frame.parentStory.textContainers = frame.parentStory.textContainers.filter(f => f !== frame); if (!frame.parentStory.textContainers.length) doc.stories.rows = doc.stories.rows.filter(s => s !== frame.parentStory); } };
            return page;
        });
        doc.pages.add(); app.activeDocument = doc; return doc;
    }
    app.documents.addItem = document;
    return { app, MeasurementUnits: { POINTS: 'points' }, RulerOrigin: { SPREAD_ORIGIN: 'spread' }, ColorModel: { PROCESS: 'process' }, ColorSpace: { RGB: 'rgb' }, UndoModes: { ENTIRE_SCRIPT: 'entire' }, SaveOptions: { NO: 'no' }, FontStatus: { INSTALLED: 1 } };
}
module.exports = { createHost, Collection };
