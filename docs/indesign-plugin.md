# InDesign UXP Plugin

## Overview

The implemented UXP panel lives in `packages/indesign-plugin/`. It connects a
customer's InDesign 18.5+ installation to Studio. Local transport, API, editing
harness and browser checks pass; native installation and layout behavior still
need a customer/test pilot. Deployment is outside the current scope.

## Features

The panel supports these customer workflows:

1. **Connect and sign in** — Bearer authentication; optional UXP secure storage
2. **Import selected copy** — Append checked outputs to the active document
3. **Update selected imports** — Refresh linked text while keeping local edits
4. **Create project deck** — Create a separate document from exported deck data
5. **Apply brand styles** — Style only the selected project's linked stories
6. **Preview copy-back** — Send a reviewed text snapshot into a separate draft
7. **Check document layout** — Report overset text, missing fonts and local edits

Copy-back creates a new text output; it does not synchronize arbitrary document
layout or resolve simultaneous edits. Retries return the same draft through a
persisted request ID. Original content, approvals and workflow status are kept.
Plain-text import preserves Markdown tables as text; native table generation
is not part of this panel version.

## Architecture

```text
InDesign UXP Plugin
  → reachable BrandStack API (bearer authentication; cookies omitted)
    → GET /projects — list accessible projects
    → GET /projects/{id}/outputs — project text outputs
    → POST /projects/{id}/exports/deck-json — structured deck
    → POST /projects/{id}/indesign/copy-back — retry-safe review draft
```

## Files

- `manifest.json` — UXP plugin manifest (permissions, entry points)
- `index.html` — Panel UI layout
- `index.js` — Panel state, selection, preview and action handlers
- `client.js` — Scoped connection, bearer authentication and request deadlines
- `document.js` — Native editing, story labels, conflict checks and copy-back
- `config.js` — Bundle-specific default Studio URL and allowed origins
- `styles.css` — Panel styling
- `icons/` — Plugin icons
- `README.md` — Installation and usage instructions

## Installation

See `packages/indesign-plugin/README.md` for detailed installation instructions.

## Requirements

- Customer/test machine with licensed Adobe InDesign v18.5+ (UXP plugins)
- BrandStack API reachable from that machine and included in manifest network permissions
- A BrandStack account with appropriate project permissions (member or higher for copy-back)

Standalone `.idjs` scripts require InDesign v18.0+. Packaged plugins use `.ccx`;
see [Adobe's distribution guide](https://developer.adobe.com/indesign/uxp/introduction/next-steps/distribution/packaging/).

Prepare a development source ZIP with `python3 scripts/package_indesign_plugin.py`.
For a customer URL, use `--server-url` and an Adobe-issued `--plugin-id` before
packaging the final CCX with Adobe UDT. See the plugin README for the complete
installation, security, test commands and native acceptance checklist.
