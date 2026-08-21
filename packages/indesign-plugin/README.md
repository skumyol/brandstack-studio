# BrandStack Studio — InDesign UXP Plugin

A UXP plugin panel for Adobe InDesign that connects to your BrandStack Studio instance and lets you pull brand strategy content directly into your InDesign documents.

## Features

7 actions per the BrandStack workflow:

1. **Insert Brand Story** — Fetches the `brand_story` output and inserts it as styled text frames on the current page.
2. **Generate Page Layout** — Fetches deck JSON and creates a new InDesign document with one page per slide, with positioned title and body text frames.
3. **Apply Brand Styles** — Creates/updates paragraph styles (BSTitle, BSSubtitle, BSBody, BSPageNum) and an accent color swatch from the project's visual style.
4. **Create Naming Route Page** — Fetches `naming_routes` output and creates a new page with a structured table (Route Name, Rationale, Risk Level).
5. **Create Experience Blueprint** — Fetches `experience_blueprint` output and creates a new page with a 4-column table (Touchpoint, Moment, Emotion, Action).
6. **Export Copy Back** — Reads all text frames from the active document and uploads them to BrandStack as a `client_review` output.
7. **Run Layout QA** — Scans the active document for overset text, empty frames, unstyled paragraphs, page count, and color definitions. Displays a report in the panel.

## Installation

### Prerequisites
- Adobe InDesign 2023+ (v18.0+)
- [UXP Developer Tool](https://developer.adobe.com/indesign/uxp/devtool/) (for loading unpacked plugins)
- BrandStack Studio API running (default: `http://localhost:9876`)

### Steps

1. Download the [UXP Developer Tool](https://developer.adobe.com/indesign/uxp/devtool/) from Adobe.
2. Open UXP Developer Tool.
3. Click **Add Plugin**.
4. Select the `manifest.json` file from this directory.
5. Click **Load** to load the plugin into InDesign.
6. The BrandStack Studio panel will appear in InDesign's Window > Panels menu.

### For end users (packaged `.uxp` file)

Once the plugin is ready for distribution:

1. Package as a `.uxp` file using UXP Developer Tool.
2. Double-click the `.uxp` file to install via Adobe Creative Cloud.
3. The panel will be available under **Window > Extensions > BrandStack Studio**.

## Usage

1. **Login** — Enter your BrandStack server URL, email, and password. Click Login.
2. **Select a project** — Use the dropdown to pick a project.
3. **View outputs** — The panel lists all outputs in the selected project.
4. **Run actions** — Click any of the 7 action buttons to work with the content in InDesign.

## Configuration

The server URL is configurable in the login screen. The manifest declares network permissions for `localhost` and `127.0.0.1`. For production deployments, add your server domain to `manifest.json` under `requiredPermissions.network.domains`.

## File Structure

```
indesign-plugin/
├── manifest.json    — UXP plugin manifest (v5)
├── index.html       — Panel UI
├── index.js         — Plugin logic (API + InDesign DOM)
├── styles.css       — Dark theme styling
├── icons/
│   ├── icon-24.png      — Panel icon (24×24)
│   └── icon-24@2x.png   — Panel icon (48×48, retina)
└── README.md        — This file
```

## API Endpoints Used

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/auth/login` | POST | Authentication (cookie-based) |
| `/projects` | GET | List user's projects |
| `/projects/{id}/outputs` | GET | List outputs in a project |
| `/projects/{id}/exports/deck-json` | POST | Get structured deck JSON |
| `/projects/{id}/outputs` | POST | Create new output (Export Copy Back) |

## Limitations

- Requires InDesign 18.0+ (UXP support)
- Network permissions must include your BrandStack server domain
- Cookie-based auth — the plugin must be able to reach the API server
- No offline mode — all actions require API connectivity
