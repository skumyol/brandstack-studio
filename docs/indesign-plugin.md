# InDesign UXP Plugin

## Overview

The BrandStack UXP plugin for Adobe InDesign (Phase 15) enables direct integration between BrandStack projects and InDesign layouts. Located in `packages/indesign-plugin/`.

## Features

The plugin provides a BrandStack panel inside InDesign with 7 actions:

1. **Connect** — Authenticate to BrandStack API via token
2. **Pull Project** — Fetch project data and metadata from BrandStack
3. **Pull Deck** — Fetch deck JSON (slides, titles, bullets) from BrandStack
4. **Create Text Frames** — Generate InDesign text frames from deck slides
5. **Apply Styles** — Apply font, accent color, and layout from the project's style profile
6. **Push Changes** — Send layout changes back to BrandStack
7. **Disconnect** — Clear authentication and project context

## Architecture

```text
InDesign UXP Plugin
  → BrandStack API (token auth)
    → GET /projects/{id} — project data
    → GET /projects/{id}/outputs — deck JSON
    → POST /projects/{id}/outputs — push changes
```

## Files

- `manifest.json` — UXP plugin manifest (permissions, entry points)
- `index.html` — Panel UI layout
- `index.js` — Plugin logic (API calls, InDesign DOM manipulation)
- `styles.css` — Panel styling
- `icons/` — Plugin icons
- `README.md` — Installation and usage instructions

## Installation

See `packages/indesign-plugin/README.md` for detailed installation instructions.

## Requirements

- Adobe InDesign 2023+ (UXP support)
- BrandStack API running and accessible
- Valid BrandStack auth token
