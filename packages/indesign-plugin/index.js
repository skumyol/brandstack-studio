"use strict";
const { StudioClient } = require("./client.js");
const { createDocumentService, newRequestId } = require("./document.js");
const config = require("./config.js");
const SESSION_KEY = "brandstack.session.v1";

function createPanel({ document, client, documents, secureStorage, decodeBytes, settings }) {
    const $ = id => document.getElementById(id);
    let projects = [], outputs = [], selected = new Set(), project = null, preview = null, busy = false, disposed = false;
    const source = () => ({ server: client.base, projectId: project.id, projectName: project.name });
    const show = (id, visible) => $(id).classList.toggle("hidden", !visible);
    function status(text, level = "info", login = false) {
        const element = $(login ? "loginStatus" : "actionStatus"); element.textContent = text; element.className = `status ${level}`;
    }
    function controls() {
        for (const id of ["btnLogin", "btnLogout", "projectSelect", "btnRefresh", "btnCancelBack", "reviewTitle"]) $(id).disabled = busy;
        for (const id of ["btnImport", "btnUpdate"]) $(id).disabled = busy || !project || !selected.size;
        for (const id of ["btnPageLayout", "btnApplyStyles", "btnLayoutQA"]) $(id).disabled = busy || !project;
        $("btnPreviewBack").disabled = busy || !project || project.can_edit === false;
        $("btnSendBack").disabled = busy || !preview || project?.can_edit === false;
        for (const input of $("outputList").querySelectorAll("input")) input.disabled = busy;
        $("selectionCount").textContent = `${selected.size} selected`;
    }
    function hidePreview() { preview = null; show("copyBackPreview", false); }
    async function forget() { if (secureStorage) { try { await secureStorage.removeItem(SESSION_KEY); } catch (_) {} } }
    async function signOut(message = "") {
        client.clear(); projects = []; outputs = []; selected.clear(); project = null; hidePreview(); await forget();
        for (const id of ["password", "reviewCopy", "reviewTitle"]) $(id).value = "";
        $("outputList").textContent = ""; show("qaReport", false); show("mainPanel", false); show("loginSection", true);
        status("");
        status(message, message ? "error" : "info", true);
    }
    async function run(operation, loginStatus = false) {
        if (busy || disposed) return; busy = true; controls();
        try { await operation(); }
        catch (error) {
            if (error.status === 401 && !loginStatus) await signOut("Your session expired. Sign in again.");
            else status(error.message || "The action could not finish. Try again.", "error", loginStatus);
        } finally { busy = false; if (!disposed) controls(); }
    }
    function renderProjects() {
        const select = $("projectSelect"); select.textContent = "";
        const empty = document.createElement("option"); empty.value = ""; empty.textContent = projects.length ? "Choose a project" : "No accessible projects"; select.appendChild(empty);
        for (const item of projects) { const option = document.createElement("option"); option.value = String(item.id); option.textContent = item.name; select.appendChild(option); }
        select.value = project ? String(project.id) : "";
    }
    function renderOutputs() {
        const list = $("outputList"); list.textContent = "";
        const term = $("outputFilter").value.toLowerCase();
        const visible = outputs.filter(output => `${output.title} ${output.output_type}`.toLowerCase().includes(term));
        if (!visible.length) { const p = document.createElement("p"); p.className = "muted"; p.textContent = !project ? "Choose a project to see its saved outputs." : outputs.length ? "No matching outputs." : "No outputs yet. Save a draft in Studio, then refresh."; list.appendChild(p); }
        for (const output of visible) {
            const label = document.createElement("label"); label.className = "output-item";
            const checkbox = document.createElement("input"); checkbox.type = "checkbox"; checkbox.checked = selected.has(output.id);
            checkbox.addEventListener("change", () => { if (checkbox.checked) selected.add(output.id); else selected.delete(output.id); controls(); });
            const copy = document.createElement("span"), title = document.createElement("span"), meta = document.createElement("span");
            title.textContent = output.title; meta.className = "meta"; meta.textContent = `${output.output_type} · ${output.status} · v${output.version}`;
            copy.appendChild(title); copy.appendChild(meta); label.appendChild(checkbox); label.appendChild(copy); list.appendChild(label);
        }
        controls();
    }
    function renderConnection(user) { $("connectionName").textContent = user.name || user.email; $("connectionUrl").textContent = client.base; show("loginSection", false); show("mainPanel", true); }
    function access() { $("projectAccess").textContent = project?.can_edit === false ? "View-only access. You can import copy, but sending it back to Studio needs edit access." : ""; }
    async function refresh() {
        status("Refreshing Studio projects…"); projects = await client.projects();
        if (project) project = projects.find(row => row.id === project.id) || null;
        renderProjects(); outputs = project ? await client.outputs(project.id) : [];
        selected = new Set([...selected].filter(id => outputs.some(output => output.id === id)));
        access(); hidePreview(); renderOutputs(); status(project ? "Outputs refreshed." : projects.length ? "Choose a project to begin." : "Ask your team for project access.");
    }
    async function login() {
        const email = $("email").value.trim(), password = $("password").value;
        if (!email || !password) throw new Error("Enter your email and password.");
        status("Connecting to your Studio…", "info", true);
        await forget(); await client.connect($("serverUrl").value);
        let user; try { user = await client.login(email, password); } finally { $("password").value = ""; }
        if (settings) { try { settings.setItem("brandstack.server", client.base); } catch (_) {} }
        renderConnection(user);
        let storageWarning = "";
        if ($("rememberSession").checked) {
            try { if (!secureStorage) throw new Error(); await secureStorage.setItem(SESSION_KEY, JSON.stringify({ base: client.base, token: client.token })); }
            catch (_) { storageWarning = " Signed in for this session; secure session storage is unavailable."; }
        }
        try { await refresh(); if (storageWarning) status($("actionStatus").textContent + storageWarning, "warning"); }
        catch (error) { if (error.status === 401) await signOut("Your session expired. Sign in again."); else status(error.message, "error"); }
    }
    async function selectProject() {
        project = projects.find(row => String(row.id) === $("projectSelect").value) || null;
        outputs = []; selected.clear(); hidePreview(); show("qaReport", false); renderOutputs(); access();
        if (!project) { status("Choose a project to begin."); return; }
        status("Loading saved outputs…"); outputs = await client.outputs(project.id); renderOutputs(); status(`${outputs.length} saved output(s). Select copy to import.`);
    }
    function result(message, response) { status(message + (response.warnings?.length ? " " + [...new Set(response.warnings)].join(" ") : ""), response.warnings?.length ? "warning" : "success"); hidePreview(); }
    async function selectedFresh() {
        const rows = await client.outputs(project.id), chosen = rows.filter(output => selected.has(output.id));
        if (chosen.length !== selected.size) throw new Error("A selected output is no longer available. Refresh and select it again.");
        outputs = rows; return chosen;
    }
    const bind = (id, operation, loginStatus = false) => $(id).addEventListener("click", () => run(operation, loginStatus));
    bind("btnLogin", login, true);
    $("password").addEventListener("keydown", event => { if (event.key === "Enter") { event.preventDefault(); run(login, true); } });
    bind("btnLogout", () => signOut()); bind("btnRefresh", refresh);
    $("projectSelect").addEventListener("change", () => run(selectProject)); $("outputFilter").addEventListener("input", renderOutputs);
    bind("btnImport", async () => {
        status("Importing copy into new pages…");
        const chosen = await selectedFresh(), deck = await client.deck(project.id), response = documents.importOutputs(chosen, source(), deck.style);
        result(`Imported ${response.count} output(s). Existing page content was kept.`, response);
    });
    bind("btnUpdate", async () => { status("Checking linked copy for local edits…"); const response = documents.updateOutputs(await selectedFresh(), source()); result(`Updated ${response.count} output(s).`, response); });
    bind("btnPageLayout", async () => { status("Creating a new project deck…"); const response = documents.createDeck(await client.deck(project.id), source()); result(`Created a new document with ${response.count} page(s).`, response); });
    bind("btnApplyStyles", async () => { const deck = await client.deck(project.id), response = documents.applyStyles(source(), deck.style); result(`Applied brand styles to ${response.count} linked stories.`, response); });
    bind("btnLayoutQA", async () => {
        const reports = documents.qa(source()), list = $("qaResults"); list.textContent = "";
        for (const report of reports) { const p = document.createElement("p"); p.className = report.level; p.textContent = report.text; list.appendChild(p); }
        show("qaReport", true); status("Layout checks complete. Review the findings below.");
    });
    bind("btnPreviewBack", async () => {
        preview = documents.previewCopyBack(source()); $("reviewTitle").value = preview.title; $("reviewCopy").value = preview.content_markdown;
        $("previewSummary").textContent = `${preview.source_output_ids.length} source output(s) · ${preview.content_markdown.length.toLocaleString()} characters. Only this project's linked copy is included.`;
        show("copyBackPreview", true); status("Review the copy and title before creating a draft.");
    });
    $("reviewTitle").addEventListener("input", () => { if (preview && preview.title !== $("reviewTitle").value) preview = { ...preview, request_id: newRequestId(), title: $("reviewTitle").value }; });
    bind("btnSendBack", async () => {
        if (!preview || !$("reviewTitle").value.trim()) throw new Error("Give this review draft a title first.");
        status("Creating a review draft in Studio…"); const sent = await client.copyBack(project.id, preview);
        hidePreview(); status(`Created review draft "${sent.title}". Existing Studio outputs were kept.`, "success");
    });
    bind("btnCancelBack", async () => { hidePreview(); status("Copy-back cancelled."); });
    async function start() {
        $("serverUrl").value = settings?.getItem("brandstack.server") || config.defaultServerUrl; controls();
        if (!secureStorage) return;
        try {
            const raw = await secureStorage.getItem(SESSION_KEY), saved = JSON.parse(typeof raw === "string" ? raw : decodeBytes(raw));
            if (!saved.base || !saved.token) throw new Error(); busy = true; controls(); status("Restoring your session…", "info", true);
            const user = await client.restore(saved.base, saved.token); renderConnection(user);
            try { await refresh(); } catch (error) { if (error.status === 401) await signOut("Your session expired. Sign in again."); else status(error.message, "error"); }
        } catch (_) { await forget(); }
        finally { busy = false; controls(); }
    }
    return { start, signOut, dispose: () => { disposed = true; client.clear(); } };
}
function boot() {
    const uxp = require("uxp"), host = require("indesign");
    const client = new StudioClient({ fetch: (url, options) => fetch(url, options), allowedOrigins: config.allowedOrigins });
    const panel = createPanel({ document, client, documents: createDocumentService(host), secureStorage: uxp.storage.secureStorage, decodeBytes: raw => new TextDecoder().decode(raw), settings: localStorage });
    panel.start(); uxp.entrypoints.setup({ plugin: { destroy() { panel.dispose(); } }, panels: { brandstackPanel: { show() {} } } });
}
if (typeof document !== "undefined") document.addEventListener("DOMContentLoaded", boot);
if (typeof module !== "undefined") module.exports = { createPanel };
