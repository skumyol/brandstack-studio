"use strict";

class StudioError extends Error {
    constructor(message, status = 0) { super(message); this.status = status; }
}

function serverAddress(value) {
    const address = String(value || "").trim().replace(/\/+$/, "");
    const match = /^(https?):\/\/(\[[a-f0-9:]+\]|[a-z0-9.-]+)(:\d{1,5})?(\/[^\s?#]*)?$/i.exec(address);
    if (!match || /[\\\x00-\x20]/.test(address)) throw new StudioError("Enter a Studio URL such as https://studio.example.com.");
    const protocol = match[1].toLowerCase(), host = match[2].toLowerCase();
    if (protocol !== "https" && !["localhost", "127.0.0.1", "[::1]"].includes(host)) {
        throw new StudioError("Use HTTPS for a remote Studio connection.");
    }
    let path = match[4] || "";
    try { if (decodeURIComponent(path).split("/").some(part => part === "." || part === "..")) throw new Error(); }
    catch (_) { throw new StudioError("The Studio URL has an invalid path."); }
    const port = match[3] || "";
    if (port && (Number(port.slice(1)) < 1 || Number(port.slice(1)) > 65535)) throw new StudioError("The Studio URL has an invalid port.");
    const origin = `${protocol}://${host}${port === ':443' && protocol === 'https' ? '' : port}`;
    return { origin, base: origin + path };
}

class StudioClient {
    constructor({ fetch, allowedOrigins, timeoutMs = 30000, onUnauthorized = () => {} }) {
        this.fetch = fetch;
        this.allowedOrigins = allowedOrigins;
        this.timeoutMs = timeoutMs;
        this.onUnauthorized = onUnauthorized;
        this.base = "";
        this.token = "";
        this.revision = 0;
    }

    clear() { this.token = ""; this.base = ""; this.revision++; }

    async request(path, { method = "GET", body, authenticated = true, base = this.base } = {}) {
        const generation = this.revision;
        if (authenticated && !this.token) throw new StudioError("Sign in to your Studio first.", 401);
        const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
        let timer;
        const deadline = new Promise((_, reject) => { timer = setTimeout(() => {
            if (controller) controller.abort();
            reject(new StudioError("The Studio request timed out. Check the connection and try again."));
        }, this.timeoutMs); });
        try {
            const operation = async () => {
                const response = await this.fetch(base + path, {
                    method, credentials: "omit", redirect: "error",
                    headers: { "Accept": "application/json", "Content-Type": "application/json", ...(authenticated ? { Authorization: `Bearer ${this.token}` } : {}) },
                    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
                    ...(controller ? { signal: controller.signal } : {}),
                });
                if (authenticated && response.status === 401 && generation === this.revision) {
                    this.clear(); this.onUnauthorized();
                }
                if (!response.ok) {
                    const messages = {
                        401: authenticated ? "Your session expired. Sign in again." : "Check your email and password.",
                        403: "This project is view-only. Ask a Studio editor to create the review draft.",
                        404: "This Studio resource is unavailable. Refresh your projects or check the Studio URL.",
                        409: "This copy-back request changed. Preview the document again before sending.",
                        422: "The document cannot be sent in its current form. Check the title and content size.",
                        429: "Too many requests. Wait a moment before trying again.",
                    };
                    throw new StudioError(messages[response.status] || "The Studio could not complete the request. Try again shortly.", response.status);
                }
                const result = await response.json().catch(() => { throw new StudioError("The Studio returned an unexpected response. Check the Studio URL."); });
                if (generation !== this.revision) throw new StudioError("The connection changed. Please try again.");
                return result;
            };
            return await Promise.race([operation(), deadline]);
        } catch (error) {
            if (error instanceof StudioError) throw error;
            throw new StudioError("Cannot reach this Studio. Check the connection and the server allowed by this plugin package.");
        } finally { clearTimeout(timer); }
    }

    async connect(value) {
        this.clear();
        const { origin, base } = serverAddress(value);
        if (!this.allowedOrigins.includes(origin)) throw new StudioError("This Studio is not enabled in your plugin package. Ask your administrator for a package configured for this URL.");
        const candidates = /\/api$/.test(base) ? [base] : [base + "/api", base];
        for (const candidate of candidates) {
            try {
                const health = await this.request("/health", { authenticated: false, base: candidate });
                if (health && health.ok === true) { this.base = candidate; return candidate; }
            } catch (error) { if (error.status && ![404, 405].includes(error.status)) throw error; }
        }
        throw new StudioError("No BrandStack API was found at this URL.");
    }

    async login(email, password) {
        if (!this.base) throw new StudioError("Connect to a Studio first.");
        const data = await this.request("/auth/login", { method: "POST", body: { email: email.trim(), password }, authenticated: false });
        if (!data || typeof data.access_token !== "string" || !data.access_token || !data.user) throw new StudioError("The Studio returned an invalid sign-in response.");
        this.token = data.access_token;
        return data.user;
    }

    async restore(base, token) {
        const address = serverAddress(base);
        if (!this.allowedOrigins.includes(address.origin)) throw new StudioError("The saved Studio is not allowed by this plugin package.");
        this.clear(); this.base = address.base; this.token = token;
        try { return await this.request("/auth/me"); }
        catch (error) { this.clear(); throw error; }
    }

    async projects() {
        const rows = await this.request("/projects");
        if (!Array.isArray(rows)) throw new StudioError("The Studio returned an invalid project list.");
        return rows;
    }
    async outputs(id) {
        const rows = await this.request(`/projects/${Number(id)}/outputs`);
        if (!Array.isArray(rows)) throw new StudioError("The Studio returned an invalid output list.");
        return rows;
    }
    deck(id) { return this.request(`/projects/${Number(id)}/exports/deck-json`, { method: "POST" }); }
    copyBack(id, preview) { return this.request(`/projects/${Number(id)}/indesign/copy-back`, { method: "POST", body: preview }); }
}

module.exports = { StudioClient, StudioError, serverAddress };
