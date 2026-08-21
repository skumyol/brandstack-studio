# Exports

BrandStack supports multiple export formats for different use cases.

## InDesign `.idjs` (ExtendScript)

Generates an ExtendScript (`.idjs`) file that creates a deck skeleton in InDesign:
- Cover slide with large title + subtitle
- Content slides with title + body text frames
- Closing slide
- 16:9 page dimensions (1920x1080px at 72dpi)
- Visual style applied (font, accent color from org style profile)

Implemented in `app/services/indesign.py`. Should be treated as a design-ready draft, not final design.

## IDML (InDesign Markup Language)

Generates a `.idml` file — a ZIP archive of XML files that Adobe InDesign can open directly:
- No external dependencies (pure Python stdlib: `zipfile` + `xml.sax.saxutils`)
- Each slide becomes a Spread with positioned TextFrames
- Text content goes into Stories (one per text frame)
- Page dimensions in points (1440x810pt = 1920x1080px at 72dpi)

Implemented in `app/services/idml_export.py` (Phase 13).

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
- BrandStack panel inside InDesign
- 7 actions: connect, pull project, pull deck, create text frames, apply styles, push changes, disconnect
- Connects to BrandStack API via token-based auth
- Pulls project data and deck JSON, creates InDesign text frames
- Pushes layout changes back to BrandStack

See `packages/indesign-plugin/README.md` for plugin installation and usage.
