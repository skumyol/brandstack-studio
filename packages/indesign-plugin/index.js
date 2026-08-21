/**
 * BrandStack Studio — InDesign UXP Plugin
 *
 * Connects to BrandStack API, fetches project outputs,
 * and provides 7 actions for working with brand content in InDesign.
 */

const { app, ColorModel, MeasurementUnits, HorizontalAlignment } = require("indesign");

// ─── State ──────────────────────────────────────────────────────────────

let _serverUrl = "http://localhost:8765";
let _projects = [];
let _outputs = [];
let _selectedProjectId = null;

// ─── API Helpers ────────────────────────────────────────────────────────

async function apiFetch(path, options = {}) {
    const url = `${_serverUrl}${path}`;
    const res = await fetch(url, {
        ...options,
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {}),
        },
    });
    if (!res.ok) {
        const text = await res.text().catch(() => "");
        throw new Error(`API ${res.status}: ${text || res.statusText}`);
    }
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
        return res.json();
    }
    return res.text();
}

async function apiLogin(email, password) {
    return apiFetch("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
    });
}

async function apiGetProjects() {
    return apiFetch("/projects");
}

async function apiGetOutputs(projectId) {
    return apiFetch(`/projects/${projectId}/outputs`);
}

async function apiGetDeckJson(projectId, template = "strategy_deck", visualStyle = "editorial_minimal") {
    return apiFetch(`/projects/${projectId}/exports/deck-json?template=${template}&visual_style=${visualStyle}`, {
        method: "POST",
    });
}

async function apiCreateOutput(projectId, data) {
    return apiFetch(`/projects/${projectId}/outputs`, {
        method: "POST",
        body: JSON.stringify(data),
    });
}

// ─── InDesign Helpers ───────────────────────────────────────────────────

function ensureDocument() {
    if (!app.documents.length) {
        app.documents.add();
    }
    return app.documents.item(0);
}

function getOrCreateParagraphStyle(doc, name, props = {}) {
    let style = doc.paragraphStyles.item(name);
    try {
        let n = style.name;
    } catch (e) {
        style = doc.paragraphStyles.add({ name });
    }
    if (props.fontFamily) style.appliedFont = props.fontFamily;
    if (props.fontStyle) style.fontStyle = props.fontStyle;
    if (props.pointSize) style.pointSize = props.pointSize;
    if (props.leading) style.leading = props.leading;
    if (props.alignment) style.alignment = props.alignment;
    if (props.spaceAfter) style.spaceAfter = props.spaceAfter;
    if (props.spaceBefore) style.spaceBefore = props.spaceBefore;
    return style;
}

function getOrCreateColor(doc, name, hexColor) {
    let color = doc.colors.item(name);
    try {
        let n = color.name;
    } catch (e) {
        const r = parseInt(hexColor.substr(1, 2), 16);
        const g = parseInt(hexColor.substr(3, 2), 16);
        const b = parseInt(hexColor.substr(5, 2), 16);
        color = doc.colors.add({
            name,
            model: ColorModel.process,
            colorValue: [r / 255 * 100, g / 255 * 100, b / 255 * 100, 0],
        });
    }
    return color;
}

function parseMarkdownParagraphs(text) {
    return text
        .split("\n")
        .map(line => line.trim())
        .filter(line => line.length > 0)
        .map(line => line.replace(/^#+\s*/, "").replace(/^\*\*|\*\*$/g, "").replace(/^[-•]\s*/, ""));
}

function hexToPoints(hex) {
    // Convert pixel value to points (1px ≈ 0.75pt at 96dpi)
    return hex * 0.75;
}

// ─── Action 1: Insert Brand Story ───────────────────────────────────────

async function actionInsertBrandStory() {
    const storyOutput = _outputs.find(o => o.output_type === "brand_story");
    if (!storyOutput) {
        showStatus("No brand_story output found in this project", "error");
        return;
    }

    const doc = ensureDocument();
    const page = doc.pages.item(0);

    // Title frame
    const titleFrame = page.textFrames.add();
    titleFrame.geometricBounds = ["36pt", "36pt", "72pt", "540pt"];
    titleFrame.contents = storyOutput.title;
    titleFrame.paragraphs.item(0).pointSize = 32;
    titleFrame.paragraphs.item(0).appliedFont = "Georgia";
    titleFrame.paragraphs.item(0).fontStyle = "Bold";

    // Body frame
    const bodyFrame = page.textFrames.add();
    bodyFrame.geometricBounds = ["90pt", "36pt", "720pt", "540pt"];
    const paragraphs = parseMarkdownParagraphs(storyOutput.content_markdown);
    bodyFrame.contents = paragraphs.join("\r");

    // Apply body styling
    for (let i = 0; i < bodyFrame.paragraphs.length; i++) {
        bodyFrame.paragraphs.item(i).pointSize = 14;
        bodyFrame.paragraphs.item(i).appliedFont = "Georgia";
        bodyFrame.paragraphs.item(i).spaceAfter = "8pt";
    }

    showStatus("Brand story inserted on page 1", "success");
}

// ─── Action 2: Generate Page Layout ─────────────────────────────────────

async function actionGeneratePageLayout() {
    if (!_selectedProjectId) {
        showStatus("Select a project first", "error");
        return;
    }

    showStatus("Fetching deck JSON...", "info");
    const deck = await apiGetDeckJson(_selectedProjectId);
    const style = deck.style || {};
    const margin = hexToPoints(style.margin || 48);
    const fontName = style.font || "Georgia";
    const accentHex = style.accent || "#1a1a1a";

    const doc = app.documents.add();
    doc.documentPreferences.pageWidth = "1440pt";
    doc.documentPreferences.pageHeight = "810pt";

    // Create styles
    const accentColor = getOrCreateColor(doc, "BrandStack Accent", accentHex);
    getOrCreateParagraphStyle(doc, "BSTitle", { fontFamily: fontName, fontStyle: "Bold", pointSize: 36, spaceAfter: "12pt" });
    getOrCreateParagraphStyle(doc, "BSSubtitle", { fontFamily: fontName, pointSize: 20, spaceAfter: "6pt" });
    getOrCreateParagraphStyle(doc, "BSBody", { fontFamily: fontName, pointSize: 16, spaceAfter: "6pt" });
    getOrCreateParagraphStyle(doc, "BSPageNum", { fontFamily: fontName, pointSize: 10, alignment: HorizontalAlignment.rightAlign });

    const slides = deck.slides || [];
    for (let i = 0; i < slides.length; i++) {
        const slide = slides[i];
        let page;
        if (i === 0) {
            page = doc.pages.item(0);
        } else {
            page = doc.pages.add();
        }

        const isCover = slide.type === "cover";
        const titleText = slide.title || "";
        const bodyText = slide.body || slide.subtitle || "";

        // Title frame
        const titleFrame = page.textFrames.add();
        if (isCover) {
            titleFrame.geometricBounds = [`${margin + 20}pt`, `${margin + 30}pt`, `${margin + 90}pt`, `${1440 - margin - 100}pt`];
        } else {
            titleFrame.geometricBounds = [`${margin}pt`, `${margin + 30}pt`, `${margin + 60}pt`, `${1440 - margin - 60}pt`];
        }
        titleFrame.contents = titleText;
        titleFrame.paragraphs.item(0).appliedParagraphStyle = doc.paragraphStyles.item("BSTitle");
        titleFrame.paragraphs.item(0).fillColor = accentColor;

        // Body frame
        if (bodyText) {
            const bodyFrame = page.textFrames.add();
            if (isCover) {
                bodyFrame.geometricBounds = [`${margin + 100}pt`, `${margin + 35}pt`, `${margin + 140}pt`, `${1440 - margin - 150}pt`];
                bodyFrame.paragraphs.item(0).appliedParagraphStyle = doc.paragraphStyles.item("BSSubtitle");
            } else {
                bodyFrame.geometricBounds = [`${margin + 70}pt`, `${margin + 35}pt`, `${810 - margin - 20}pt`, `${1440 - margin - 150}pt`];
                bodyFrame.paragraphs.item(0).appliedParagraphStyle = doc.paragraphStyles.item("BSBody");
            }
            const paras = parseMarkdownParagraphs(bodyText);
            bodyFrame.contents = paras.join("\r");
        }

        // Page number frame
        const pnFrame = page.textFrames.add();
        pnFrame.geometricBounds = [`${810 - margin - 15}pt`, `${1440 - margin - 40}pt`, `${810 - margin}pt`, `${1440 - margin}pt`];
        pnFrame.contents = String(i + 1).padStart(2, "0");
        pnFrame.paragraphs.item(0).appliedParagraphStyle = doc.paragraphStyles.item("BSPageNum");
    }

    showStatus(`Generated ${slides.length} page layout`, "success");
}

// ─── Action 3: Apply Brand Styles ───────────────────────────────────────

async function actionApplyBrandStyles() {
    if (!_selectedProjectId) {
        showStatus("Select a project first", "error");
        return;
    }

    const deck = await apiGetDeckJson(_selectedProjectId);
    const style = deck.style || {};
    const fontName = style.font || "Georgia";
    const accentHex = style.accent || "#1a1a1a";

    const doc = ensureDocument();

    // Create accent color
    const accentColor = getOrCreateColor(doc, "BrandStack Accent", accentHex);

    // Create / update paragraph styles
    const titleStyle = getOrCreateParagraphStyle(doc, "BSTitle", {
        fontFamily: fontName, fontStyle: "Bold", pointSize: 36, spaceAfter: "12pt",
    });
    titleStyle.fillColor = accentColor;

    getOrCreateParagraphStyle(doc, "BSSubtitle", {
        fontFamily: fontName, pointSize: 20, spaceAfter: "6pt",
    });

    getOrCreateParagraphStyle(doc, "BSBody", {
        fontFamily: fontName, pointSize: 16, spaceAfter: "6pt",
    });

    getOrCreateParagraphStyle(doc, "BSPageNum", {
        fontFamily: fontName, pointSize: 10, alignment: HorizontalAlignment.rightAlign,
    });

    showStatus(`Applied brand styles: ${fontName}, accent ${accentHex}`, "success");
}

// ─── Action 4: Create Naming Route Page ─────────────────────────────────

async function actionCreateNamingRoute() {
    const namingOutput = _outputs.find(o => o.output_type === "naming_routes");
    if (!namingOutput) {
        showStatus("No naming_routes output found", "error");
        return;
    }

    const doc = ensureDocument();
    const page = doc.pages.add();

    // Title
    const titleFrame = page.textFrames.add();
    titleFrame.geometricBounds = ["36pt", "36pt", "72pt", "540pt"];
    titleFrame.contents = "Naming Routes";
    titleFrame.paragraphs.item(0).pointSize = 28;
    titleFrame.paragraphs.item(0).appliedFont = "Georgia";
    titleFrame.paragraphs.item(0).fontStyle = "Bold";

    // Parse routes from markdown — look for route names (lines with ## or **)
    const lines = namingOutput.content_markdown.split("\n");
    const routes = [];
    let currentRoute = null;
    let currentRationale = "";
    let currentRisk = "";

    for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith("##") || trimmed.startsWith("**Route")) {
            if (currentRoute) {
                routes.push({ name: currentRoute, rationale: currentRationale, risk: currentRisk });
            }
            currentRoute = trimmed.replace(/^##\s*/, "").replace(/^\*\*|\*\*$/g, "").replace(/^Route\s*\d*:\s*/, "");
            currentRationale = "";
            currentRisk = "";
        } else if (trimmed.toLowerCase().includes("rationale") || trimmed.toLowerCase().includes("why")) {
            currentRationale = trimmed.replace(/^.*?:\s*/, "");
        } else if (trimmed.toLowerCase().includes("risk")) {
            currentRisk = trimmed.replace(/^.*?:\s*/, "");
        } else if (trimmed && !trimmed.startsWith("#") && currentRoute) {
            if (!currentRationale) currentRationale = trimmed;
        }
    }
    if (currentRoute) {
        routes.push({ name: currentRoute, rationale: currentRationale, risk: currentRisk });
    }

    if (routes.length === 0) {
        // Fallback: just insert the text
        const bodyFrame = page.textFrames.add();
        bodyFrame.geometricBounds = ["90pt", "36pt", "700pt", "540pt"];
        bodyFrame.contents = parseMarkdownParagraphs(namingOutput.content_markdown).join("\r");
        showStatus("Inserted naming routes as text (no structured routes detected)", "success");
        return;
    }

    // Create table
    const tableFrame = page.textFrames.add();
    tableFrame.geometricBounds = ["90pt", "36pt", "700pt", "540pt"];
    tableFrame.contents = "";

    const table = tableFrame.tables.add();
    table.columnCount = 3;
    table.headerRowCount = 1;

    // Header
    const header = table.rows.item(0);
    header.cells.item(0).contents = "Route Name";
    header.cells.item(1).contents = "Rationale";
    header.cells.item(2).contents = "Risk Level";

    // Data rows
    for (const route of routes) {
        const row = table.rows.add();
        row.cells.item(0).contents = route.name;
        row.cells.item(1).contents = route.rationale || "—";
        row.cells.item(2).contents = route.risk || "—";
    }

    showStatus(`Created naming route table with ${routes.length} routes`, "success");
}

// ─── Action 5: Create Experience Blueprint Table ────────────────────────

async function actionCreateExperienceBlueprint() {
    const expOutput = _outputs.find(o => o.output_type === "experience_blueprint");
    if (!expOutput) {
        showStatus("No experience_blueprint output found", "error");
        return;
    }

    const doc = ensureDocument();
    const page = doc.pages.add();

    // Title
    const titleFrame = page.textFrames.add();
    titleFrame.geometricBounds = ["36pt", "36pt", "72pt", "540pt"];
    titleFrame.contents = "Experience Blueprint";
    titleFrame.paragraphs.item(0).pointSize = 28;
    titleFrame.paragraphs.item(0).appliedFont = "Georgia";
    titleFrame.paragraphs.item(0).fontStyle = "Bold";

    // Parse touchpoints from markdown
    const lines = expOutput.content_markdown.split("\n");
    const touchpoints = [];
    let current = {};

    for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith("##") || trimmed.startsWith("**Touchpoint")) {
            if (current.touchpoint) {
                touchpoints.push(current);
            }
            current = { touchpoint: trimmed.replace(/^##\s*/, "").replace(/^\*\*|\*\*$/g, ""), moment: "", emotion: "", action: "" };
        } else if (trimmed.toLowerCase().startsWith("moment")) {
            current.moment = trimmed.replace(/^.*?:\s*/, "");
        } else if (trimmed.toLowerCase().startsWith("emotion")) {
            current.emotion = trimmed.replace(/^.*?:\s*/, "");
        } else if (trimmed.toLowerCase().startsWith("action")) {
            current.action = trimmed.replace(/^.*?:\s*/, "");
        } else if (trimmed && !trimmed.startsWith("#") && !current.touchpoint) {
            current.touchpoint = trimmed;
        }
    }
    if (current.touchpoint) {
        touchpoints.push(current);
    }

    if (touchpoints.length === 0) {
        const bodyFrame = page.textFrames.add();
        bodyFrame.geometricBounds = ["90pt", "36pt", "700pt", "540pt"];
        bodyFrame.contents = parseMarkdownParagraphs(expOutput.content_markdown).join("\r");
        showStatus("Inserted experience blueprint as text", "success");
        return;
    }

    // Create table
    const tableFrame = page.textFrames.add();
    tableFrame.geometricBounds = ["90pt", "36pt", "700pt", "540pt"];
    tableFrame.contents = "";

    const table = tableFrame.tables.add();
    table.columnCount = 4;
    table.headerRowCount = 1;

    const header = table.rows.item(0);
    header.cells.item(0).contents = "Touchpoint";
    header.cells.item(1).contents = "Moment";
    header.cells.item(2).contents = "Emotion";
    header.cells.item(3).contents = "Action";

    for (const tp of touchpoints) {
        const row = table.rows.add();
        row.cells.item(0).contents = tp.touchpoint || "—";
        row.cells.item(1).contents = tp.moment || "—";
        row.cells.item(2).contents = tp.emotion || "—";
        row.cells.item(3).contents = tp.action || "—";
    }

    showStatus(`Created experience blueprint table with ${touchpoints.length} touchpoints`, "success");
}

// ─── Action 6: Export Copy Back to BrandStack ───────────────────────────

async function actionExportCopyBack() {
    if (!_selectedProjectId) {
        showStatus("Select a project first", "error");
        return;
    }

    if (!app.documents.length) {
        showStatus("No active document", "error");
        return;
    }

    const doc = app.documents.item(0);
    const frames = doc.textFrames;
    const parts = [];

    for (let i = 0; i < frames.length; i++) {
        const frame = frames.item(i);
        const content = frame.contents;
        if (content && content.trim()) {
            parts.push(content.trim());
        }
    }

    if (parts.length === 0) {
        showStatus("No text content found in document", "error");
        return;
    }

    const combinedText = parts.join("\n\n---\n\n");
    const title = `InDesign Export — ${new Date().toLocaleDateString()}`;

    showStatus("Uploading to BrandStack...", "info");
    await apiCreateOutput(_selectedProjectId, {
        title,
        output_type: "client_review",
        content_markdown: combinedText,
        content_json: {},
    });

    showStatus(`Exported ${parts.length} text frames as "${title}"`, "success");
}

// ─── Action 7: Run Layout QA ────────────────────────────────────────────

async function actionRunLayoutQA() {
    if (!app.documents.length) {
        showStatus("No active document", "error");
        return;
    }

    const doc = app.documents.item(0);
    const results = [];
    let passCount = 0;
    let failCount = 0;
    let warnCount = 0;

    // Check 1: Overset text
    let oversetCount = 0;
    for (let i = 0; i < doc.textFrames.length; i++) {
        const frame = doc.textFrames.item(i);
        try {
            if (frame.overflows) {
                oversetCount++;
            }
        } catch (e) {}
    }
    if (oversetCount === 0) {
        results.push({ status: "pass", msg: "No overset text frames" });
        passCount++;
    } else {
        results.push({ status: "fail", msg: `${oversetCount} text frame(s) with overset text` });
        failCount++;
    }

    // Check 2: Empty text frames
    let emptyCount = 0;
    for (let i = 0; i < doc.textFrames.length; i++) {
        const frame = doc.textFrames.item(i);
        try {
            if (!frame.contents || !frame.contents.trim()) {
                emptyCount++;
            }
        } catch (e) {}
    }
    if (emptyCount === 0) {
        results.push({ status: "pass", msg: "No empty text frames" });
        passCount++;
    } else {
        results.push({ status: "warn", msg: `${emptyCount} empty text frame(s)` });
        warnCount++;
    }

    // Check 3: Missing paragraph styles
    let unstyledCount = 0;
    for (let i = 0; i < doc.textFrames.length; i++) {
        const frame = doc.textFrames.item(i);
        try {
            for (let j = 0; j < frame.paragraphs.length; j++) {
                const pStyle = frame.paragraphs.item(j).appliedParagraphStyle;
                if (pStyle.name === "[No paragraph style]" || pStyle.name === "NormalParagraphStyle") {
                    unstyledCount++;
                }
            }
        } catch (e) {}
    }
    if (unstyledCount === 0) {
        results.push({ status: "pass", msg: "All paragraphs have named styles" });
        passCount++;
    } else {
        results.push({ status: "warn", msg: `${unstyledCount} paragraph(s) using default style` });
        warnCount++;
    }

    // Check 4: Page count
    const pageCount = doc.pages.length;
    if (pageCount >= 3) {
        results.push({ status: "pass", msg: `${pageCount} pages (sufficient for a deck)` });
        passCount++;
    } else {
        results.push({ status: "warn", msg: `Only ${pageCount} page(s) — typical decks have 8+` });
        warnCount++;
    }

    // Check 5: Document has colors defined
    const colorCount = doc.colors.length;
    if (colorCount >= 3) {
        results.push({ status: "pass", msg: `${colorCount} colors defined` });
        passCount++;
    } else {
        results.push({ status: "warn", msg: `Only ${colorCount} color(s) — consider adding brand colors` });
        warnCount++;
    }

    // Render report
    const reportEl = document.getElementById("qaReport");
    const resultsEl = document.getElementById("qaResults");
    reportEl.classList.remove("hidden");

    let html = "";
    for (const r of results) {
        html += `<div class="qa-item qa-${r.status}">${r.status.toUpperCase()}: ${r.msg}</div>`;
    }
    html += `<div class="qa-item" style="margin-top:6px;font-weight:600">${passCount} passed, ${warnCount} warnings, ${failCount} failed</div>`;
    resultsEl.innerHTML = html;

    showStatus(`QA complete: ${passCount} pass, ${warnCount} warn, ${failCount} fail`, failCount > 0 ? "error" : "success");
}

// ─── UI Helpers ─────────────────────────────────────────────────────────

function showStatus(msg, type = "info") {
    const el = document.getElementById("actionStatus");
    el.textContent = msg;
    el.className = `status ${type}`;
}

function setLoginStatus(msg, type = "info") {
    const el = document.getElementById("loginStatus");
    el.textContent = msg;
    el.className = `status ${type}`;
}

function showLogin() {
    document.getElementById("loginSection").classList.remove("hidden");
    document.getElementById("mainPanel").classList.add("hidden");
}

function showMainPanel() {
    document.getElementById("loginSection").classList.add("hidden");
    document.getElementById("mainPanel").classList.remove("hidden");
}

function renderProjectSelect() {
    const select = document.getElementById("projectSelect");
    select.innerHTML = '<option value="">Select a project...</option>';
    for (const p of _projects) {
        const opt = document.createElement("sp-option");
        opt.value = p.id;
        opt.textContent = p.name;
        select.appendChild(opt);
    }
}

function renderOutputList() {
    const el = document.getElementById("outputList");
    if (_outputs.length === 0) {
        el.innerHTML = '<div class="muted">No outputs in this project</div>';
        return;
    }
    let html = "";
    for (const o of _outputs) {
        html += `<div class="output-item"><input type="checkbox" data-id="${o.id}"><span>${o.title}</span><span class="output-type">${o.output_type}</span></div>`;
    }
    el.innerHTML = html;
}

// ─── Event Handlers ─────────────────────────────────────────────────────

async function onLogin() {
    const email = document.getElementById("email").value;
    const password = document.getElementById("password").value;
    _serverUrl = document.getElementById("serverUrl").value || "http://localhost:8765";

    if (!email || !password) {
        setLoginStatus("Enter email and password", "error");
        return;
    }

    setLoginStatus("Logging in...", "info");
    try {
        await apiLogin(email, password);
        setLoginStatus("Logged in!", "success");

        showMainPanel();
        showStatus("Loading projects...", "info");
        _projects = await apiGetProjects();
        renderProjectSelect();
        showStatus("", "");
    } catch (e) {
        setLoginStatus(`Login failed: ${e.message}`, "error");
    }
}

function onLogout() {
    _projects = [];
    _outputs = [];
    _selectedProjectId = null;
    showLogin();
    setLoginStatus("", "");
}

async function onProjectChange() {
    const select = document.getElementById("projectSelect");
    const pid = parseInt(select.value);
    if (!pid) {
        _outputs = [];
        _selectedProjectId = null;
        renderOutputList();
        return;
    }

    _selectedProjectId = pid;
    showStatus("Loading outputs...", "info");
    try {
        _outputs = await apiGetOutputs(pid);
        renderOutputList();
        showStatus(`Loaded ${_outputs.length} outputs`, "success");
    } catch (e) {
        showStatus(`Failed to load outputs: ${e.message}`, "error");
    }
}

// ─── Init ───────────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("btnLogin").addEventListener("click", onLogin);
    document.getElementById("btnLogout").addEventListener("click", onLogout);
    document.getElementById("projectSelect").addEventListener("change", onProjectChange);

    document.getElementById("btnInsertStory").addEventListener("click", () => withErrorHandler(actionInsertBrandStory));
    document.getElementById("btnPageLayout").addEventListener("click", () => withErrorHandler(actionGeneratePageLayout));
    document.getElementById("btnApplyStyles").addEventListener("click", () => withErrorHandler(actionApplyBrandStyles));
    document.getElementById("btnNamingRoute").addEventListener("click", () => withErrorHandler(actionCreateNamingRoute));
    document.getElementById("btnExperienceTable").addEventListener("click", () => withErrorHandler(actionCreateExperienceBlueprint));
    document.getElementById("btnExportBack").addEventListener("click", () => withErrorHandler(actionExportCopyBack));
    document.getElementById("btnLayoutQA").addEventListener("click", () => withErrorHandler(actionRunLayoutQA));
});

function withErrorHandler(fn) {
    return async () => {
        try {
            await fn();
        } catch (e) {
            showStatus(`Error: ${e.message}`, "error");
        }
    };
}
