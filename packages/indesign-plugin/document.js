"use strict";

const LINK_KEY = "brandstack.source.v1";
const MAX_PAGES = 200;
function items(collection) {
    const result = [];
    for (let i = 0; i < collection.length; i++) result.push(collection.item(i));
    return result;
}
function plainCopy(markdown) {
    return String(markdown || "").replace(/\r\n?/g, "\n")
        .replace(/^#{1,6}\s+/gm, "").replace(/\*\*([^*]+)\*\*/g, "$1")
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1 ($2)").replace(/\n/g, "\r");
}
function readLink(story) {
    try { return JSON.parse(story.extractLabel(LINK_KEY) || "null"); } catch (_) { return null; }
}
function linkedStories(doc, source) {
    return items(doc.stories).map(story => ({ story, link: readLink(story) }))
        .filter(({ link }) => link && link.server === source.server && link.projectId === source.projectId);
}
function label(story, metadata) {
    story.insertLabel(LINK_KEY, JSON.stringify({ ...metadata, baseline: String(story.contents) }));
}
function newRequestId() {
    return `indesign-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
}

function createDocumentService(host) {
    const { app, MeasurementUnits, RulerOrigin, ColorModel, ColorSpace, UndoModes, SaveOptions } = host;
    function active() {
        if (!app.documents.length) throw new Error("Open an InDesign document first, or import outputs to create one.");
        return app.activeDocument;
    }
    function edit(name, operation) {
        if (typeof app.doScript !== "function") throw new Error("InDesign's editing API is unavailable. Restart InDesign and reload the panel.");
        return app.doScript(operation, undefined, undefined, UndoModes.ENTIRE_SCRIPT, `BrandStack: ${name}`);
    }
    function points(doc, operation) {
        const prefs = doc.viewPreferences;
        const old = [prefs.horizontalMeasurementUnits, prefs.verticalMeasurementUnits, prefs.rulerOrigin];
        try {
            prefs.horizontalMeasurementUnits = MeasurementUnits.POINTS;
            prefs.verticalMeasurementUnits = MeasurementUnits.POINTS;
            prefs.rulerOrigin = RulerOrigin.SPREAD_ORIGIN;
            return operation();
        } finally {
            prefs.horizontalMeasurementUnits = old[0]; prefs.verticalMeasurementUnits = old[1]; prefs.rulerOrigin = old[2];
        }
    }
    function font(requested, warnings) {
        for (const name of [requested, "Arial Unicode MS", "Arial", "Minion Pro"]) {
            if (!name) continue;
            let candidate = app.fonts.itemByName(name);
            if (!candidate.isValid) candidate = items(app.fonts).find(item => item.isValid &&
                (item.fontFamily === name || String(item.name).split('\t')[0] === name)) || candidate;
            if (candidate.isValid) {
                if (name !== requested) warnings.push(`Font "${requested}" is unavailable, so ${name} was used instead.`);
                return candidate;
            }
        }
        throw new Error("No supported font was found. Install the project's font or Arial before importing.");
    }
    function styles(doc, style = {}, overwrite = false) {
        const warnings = [], resolvedFont = font(style.font || "Georgia", warnings);
        const hex = /^#[0-9a-f]{6}$/i.test(style.accent || "") ? style.accent : "#365B47";
        let color = doc.colors.itemByName("BrandStack Accent");
        if (!color.isValid) color = doc.colors.add({ name: "BrandStack Accent", model: ColorModel.PROCESS, space: ColorSpace.RGB, colorValue: [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)) });
        else if (overwrite) { color.space = ColorSpace.RGB; color.colorValue = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)); }
        const result = { warnings };
        for (const [role, name, size] of [["title", "BrandStack Title", 24], ["body", "BrandStack Body", 12]]) {
            let paragraphStyle = doc.paragraphStyles.itemByName(name);
            const exists = paragraphStyle.isValid;
            if (!exists) paragraphStyle = doc.paragraphStyles.add({ name });
            if (!exists || overwrite) {
                paragraphStyle.appliedFont = resolvedFont; paragraphStyle.pointSize = size;
                paragraphStyle.leading = size * 1.4; paragraphStyle.spaceAfter = "6pt";
                if (role === "title") paragraphStyle.fillColor = color;
            }
            result[role] = paragraphStyle;
        }
        return result;
    }
    function setStyle(story, paragraphStyle) {
        for (const paragraph of items(story.paragraphs)) paragraph.appliedParagraphStyle = paragraphStyle;
    }
    function frame(page, role) {
        const [top, left, bottom, right] = page.bounds.map(Number);
        const width = right - left, height = bottom - top;
        if (width < 150 || height < 210) throw new Error("The document pages are too small for this import. Use a larger page or create a project deck.");
        const margin = Math.min(40, width * 0.08, height * 0.08);
        const textFrame = page.textFrames.add();
        textFrame.geometricBounds = role === "title"
            ? [top + margin, left + margin, top + margin + 64, right - margin]
            : [top + margin + 76, left + margin, bottom - margin, right - margin];
        return textFrame;
    }
    function flow(doc, firstFrame, createdPages) {
        doc.recompose();
        let last = firstFrame;
        const story = firstFrame.parentStory;
        const containers = story.textContainers;
        if (containers && containers.length) last = containers[containers.length - 1];
        let added = 0;
        while (story.overflows) {
            if (added >= MAX_PAGES) throw new Error("The imported copy exceeds 200 continuation pages. Split this output into smaller sections.");
            const page = doc.pages.add(); createdPages.push(page);
            const next = frame(page, "body"); last.nextTextFrame = next;
            last = next; added++; doc.recompose();
        }
    }
    function validateOutputs(outputs) {
        if (!outputs.length) throw new Error("Select at least one output to import.");
        if (outputs.length > 50) throw new Error("Import at most 50 outputs at a time.");
        for (const output of outputs) {
            if (!output.id || typeof output.content_markdown !== "string" || !output.content_markdown.trim()) throw new Error("A selected output has no content. Refresh the outputs and select a completed draft.");
            if (output.content_markdown.length > 200000) throw new Error("A selected output is too large. Split it into smaller sections before importing.");
        }
    }
    function insertOne(doc, page, output, source, styleSet, createdPages) {
        const metadata = { server: source.server, projectId: source.projectId, outputId: output.id, instanceId: newRequestId(), version: output.version || 1, title: output.title };
        const heading = frame(page, "title"); heading.contents = output.title;
        setStyle(heading.parentStory, styleSet.title); label(heading.parentStory, { ...metadata, role: "title" });
        const body = frame(page, "body"); body.contents = plainCopy(output.content_markdown);
        setStyle(body.parentStory, styleSet.body); label(body.parentStory, { ...metadata, role: "body" });
        flow(doc, body, createdPages);
    }

    function importOutputs(outputs, source, style) {
        validateOutputs(outputs);
        const createdPages = [], isNew = !app.documents.length;
        let doc;
        return edit("Import selected outputs", () => {
            doc = isNew ? app.documents.add() : active();
            try { return points(doc, () => {
                const styleSet = styles(doc, style);
                outputs.forEach((output, i) => {
                    const page = isNew && i === 0 ? doc.pages.item(0) : doc.pages.add();
                    if (!(isNew && i === 0)) createdPages.push(page);
                    insertOne(doc, page, output, source, styleSet, createdPages);
                });
                return { count: outputs.length, warnings: styleSet.warnings };
            }); } catch (error) {
                if (isNew) doc.close(SaveOptions.NO);
                else createdPages.reverse().forEach(page => { if (page.isValid) page.remove(); });
                throw error;
            }
        });
    }

    function createDeck(deck, source) {
        if (!deck || !Array.isArray(deck.slides) || !deck.slides.length || deck._validation_errors?.length) throw new Error("The Studio returned an invalid deck. Check its outputs before creating pages.");
        if (deck.slides.length > 200) throw new Error("This deck exceeds 200 slides. Create a smaller deck first.");
        return edit("Create project deck", () => {
            const doc = app.documents.add(), createdPages = [];
            try { return points(doc, () => {
                doc.documentPreferences.facingPages = false;
                doc.documentPreferences.pageWidth = "1440pt"; doc.documentPreferences.pageHeight = "810pt";
                const styleSet = styles(doc, deck.style);
                deck.slides.forEach((slide, i) => {
                    const page = i ? doc.pages.add() : doc.pages.item(0);
                    const output = { id: `deck:${slide.id || i}`, version: 1, title: slide.title || source.projectName, content_markdown: slide.body || slide.subtitle || " " };
                    insertOne(doc, page, output, source, styleSet, createdPages);
                });
                return { count: doc.pages.length, warnings: styleSet.warnings };
            }); } catch (error) { doc.close(SaveOptions.NO); throw error; }
        });
    }

    function updateOutputs(outputs, source) {
        validateOutputs(outputs);
        const doc = active(), links = linkedStories(doc, source), plans = [], skipped = [];
        for (const output of outputs) {
            const matching = links.filter(({ link }) => link.outputId === output.id);
            if (!matching.length) { skipped.push(`${output.title}: no linked import in this document.`); continue; }
            if (matching.some(({ story, link }) => String(story.contents) !== link.baseline || (link.version || 1) > output.version || story.tables.length)) {
                skipped.push(`${output.title}: contains local edits, a newer imported version or native tables; kept unchanged.`); continue;
            }
            for (const entry of matching) plans.push({ ...entry, text: entry.link.role === "title" ? output.title : plainCopy(output.content_markdown), output });
        }
        if (!plans.length) return { count: 0, warnings: skipped };
        return edit("Update imported copy", () => points(doc, () => {
            const snapshots = plans.map(({ story }) => ({ story, text: String(story.contents), metadata: story.extractLabel(LINK_KEY) }));
            const createdPages = [];
            try {
                for (const plan of plans) {
                    plan.story.contents = plan.text;
                    label(plan.story, { ...plan.link, version: plan.output.version, title: plan.output.title });
                    if (plan.link.role === "body") flow(doc, plan.story.textContainers[0], createdPages);
                }
            } catch (error) {
                snapshots.forEach(({ story, text, metadata }) => { story.contents = text; story.insertLabel(LINK_KEY, metadata); });
                createdPages.reverse().forEach(page => { if (page.isValid) page.remove(); });
                throw error;
            }
            return { count: new Set(plans.map(plan => plan.output.id)).size, warnings: skipped };
        }));
    }

    function applyStyles(source, style) {
        const doc = active(), links = linkedStories(doc, source);
        if (!links.length) throw new Error("This document has no imports linked to the selected Studio project.");
        return edit("Apply brand styles", () => {
            const styleSet = styles(doc, style, true);
            links.forEach(({ story, link }) => setStyle(story, styleSet[link.role === "title" ? "title" : "body"]));
            return { count: links.length, warnings: styleSet.warnings };
        });
    }

    function tableText(table) {
        return items(table.rows).map(row => items(row.cells).map(cell => String(cell.contents).replace(/\r/g, " / ")).join(" | ")).join("\n");
    }
    function previewCopyBack(source) {
        const doc = active(), allLinks = linkedStories(doc, source), links = allLinks.filter(({ link }) => link.role === "body");
        if (!links.length) throw new Error("No imported copy is linked to this Studio project. Import an output first.");
        const text = links.map(({ story, link }) => {
            let content = String(story.contents).replace(/\r/g, "\n");
            const tables = items(story.tables).map(tableText);
            for (const table of tables) content = content.replace(/\u0016/, () => `\n${table}\n`);
            // Preserve table text even when a host version uses a different marker.
            if (tables.length && !/\u0016/.test(String(story.contents))) content += "\n\n" + tables.join("\n\n");
            const heading = allLinks.find(entry => entry.link.role === 'title' && entry.link.instanceId === link.instanceId);
            return `## ${heading ? String(heading.story.contents) : link.title || 'Imported copy'}\n\n${content}`;
        }).join("\n\n---\n\n");
        if (!text.trim() || text.length > 200000) throw new Error("The linked copy is empty or exceeds 200,000 characters. Split it into smaller documents.");
        return {
            request_id: newRequestId(), title: `InDesign review: ${doc.name || source.projectName}`.slice(0, 200),
            content_markdown: text, source_document: String(doc.name || "Untitled").slice(0, 255),
            source_output_ids: [...new Set(links.map(({ link }) => link.outputId).filter(id => Number.isInteger(id)))],
        };
    }

    function qa(source) {
        const doc = active(), result = [], links = linkedStories(doc, source);
        const frames = items(doc.textFrames);
        const overset = frames.filter(textFrame => textFrame.overflows).length;
        result.push({ level: overset ? "error" : "success", text: overset ? `${overset} overset text frame(s). Add space or shorten the copy.` : "No overset text frames." });
        const empty = frames.filter(textFrame => !String(textFrame.contents || "").trim()).length;
        if (empty) result.push({ level: "warning", text: `${empty} empty frame(s); inspect continuation pages after shortening copy.` });
        const edited = links.filter(({ story, link }) => String(story.contents) !== link.baseline).length;
        result.push({ level: "info", text: `${links.length} linked stories; ${edited} contain local edits.` });
        const missingFonts = items(doc.fonts).filter(f => String(f.status).toLowerCase().includes("notavailable") || (host.FontStatus && f.status !== host.FontStatus.INSTALLED));
        if (missingFonts.length) result.push({ level: "warning", text: `Unavailable font(s): ${missingFonts.map(f => f.name).join(', ')}.` });
        result.push({ level: "info", text: `${doc.pages.length} page(s). Check CJK shaping and final typography visually in InDesign.` });
        return result;
    }
    return { importOutputs, createDeck, updateOutputs, applyStyles, previewCopyBack, qa };
}

module.exports = { createDocumentService, plainCopy, LINK_KEY, readLink, newRequestId };
