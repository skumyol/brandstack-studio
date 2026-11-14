# Exports

BrandStack supports multiple export formats for different use cases.

## InDesign `.idjs` (UXP JavaScript)

Generates a UXP JavaScript (`.idjs`) file that creates a deck skeleton in a UXP-capable version of InDesign:
- Cover slide with large title + subtitle
- Content slides with title + body text frames
- Closing slide
- 16:9 page dimensions (1440 × 810 points)
- Visual style applied (font, accent color from org style profile)

Implemented in `app/services/indesign.py`. Should be treated as a design-ready draft, not final design.

The script uses `require("indesign")`; it is not an ExtendScript `.jsx` file.
The export tests execute generated JavaScript against a small DOM harness to
verify bilingual text, escaping, frame creation, page size, font choice and colour.
IDML tests verify XML, unique object IDs, package references and CJK text retention.
These checks do not prove native font substitution, text shaping or overset behavior.
Open both formats in licensed InDesign before delivering layouts to a client.

## IDML (InDesign Markup Language)

Generates a `.idml` file — a ZIP archive of XML files that Adobe InDesign can open directly:
- No external dependencies (pure Python stdlib: `zipfile` + `xml.sax.saxutils`)
- Each slide becomes a Spread with positioned TextFrames
- Text content goes into Stories (one per text frame)
- Page dimensions in points (1440 × 810pt)

Implemented in `app/services/idml_export.py` (Phase 13).

## PDF

Download from **Outputs → Export → PDF**. The API renders a searchable strategy document using ReportLab and bundled Charter, Merriweather Sans, and Chinese fallback fonts. Headings, emphasis, links, lists, code, and tables retain their structure. Long text and table rows continue across pages; tables repeat their header. Documents use A4 portrait, switching to landscape when a table has five or more columns. Page numbers and the project name appear on each page.

PDF is a full-document export, independent of deck template/style settings. Like the other studio exports, it includes private drafts. Sign-in and project access are required; a client review token cannot download it. Font assets and licenses ship with the API, so no browser, office application, system font installation, or font-service connection is required to generate a PDF.

Implemented in `apps/api/app/services/pdf_export.py`; endpoint: `POST /projects/{project_id}/exports/pdf`.

## DOCX

Generates a Word document via `python-docx`:
- Project name as heading
- Each output as a titled section
- Plain markdown paragraphs

Implemented in `app/services/exports.py`.

## PPTX

Generates a PowerPoint presentation via `python-pptx`:
- 16:9 widescreen layout (13.333" x 7.5")
- Each output becomes a slide with title + body
- Visual style drives font and accent color (from org style profile)
- Template selection: `strategy_deck` (default)

Implemented in `app/services/exports.py`.

## Deck JSON

Structured JSON representation of the deck for the visual editor:
- Slides with type (cover, content, closing), title, bullets, notes
- Used by the DeckPreview component for inline editing

Implemented in `app/services/deck.py`.

## HTML Deck Preview

In-browser visual slide preview with:
- Inline editing of slide titles and bullets
- Drag-to-reorder slides
- Add/remove slides
- Visual style rendering (font, accent color)

Implemented in `apps/web/components/workspace/DeckPreview.tsx`.

## Export Tracking

All exports are tracked via `ExportJob` records (project_id, export_type, status, file_reference, timestamp).

## InDesign UXP Plugin

A dedicated UXP plugin for Adobe InDesign (Phase 15) is in `packages/indesign-plugin/`:
- Implemented panel; native loading/layout still require a customer/test pilot
- Runs on the customer's InDesign installation (v18.5+)
- Signs in to a reachable BrandStack API using a bearer token, with optional UXP secure storage
- Inserts content, generates pages, applies styles and reports layout issues
- Imports checked outputs onto new pages and protects locally edited linked text during updates
- Copy-back previews linked project text and creates a separate, retry-safe review draft

IDML file handoff does not require this plugin, an API connection from InDesign,
or InDesign installed on the development machine.

See `packages/indesign-plugin/README.md` for plugin installation and usage.
