import json
from pathlib import Path

_VISUAL_PRINCIPLES_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "packages" / "visual-principles" / "frontend-principles.md"

def _load_visual_principles() -> str:
    try:
        return _VISUAL_PRINCIPLES_PATH.read_text().strip()
    except Exception:
        return ""

def esc(value: str) -> str:
    return json.dumps(value or "")

def generate_idjs(deck: dict) -> str:
    style = deck.get("style", {})
    margin = style.get("margin", 48)
    font_name = style.get("font", "Georgia")
    accent_color = style.get("accent", "#1a1a1a")

    lines = [
        "// BrandStack Studio - InDesign IDJS Draft Export",
        f"// Visual style: {style.get('visual_style', 'editorial_minimal')}",
        f"// Grid: {style.get('grid', '12-column')}, Margin: {margin}px, Font: {font_name}",
        "var doc = app.documents.add();",
        "doc.documentPreferences.pageWidth = '1920px';",
        "doc.documentPreferences.pageHeight = '1080px';",
        f"var margin = {margin};",
        f"var accentColor = '{accent_color}';",
        f"var fontName = '{font_name}';",
        "function addText(page, text, x, y, w, h, size) {",
        "  var frame = page.textFrames.add();",
        "  frame.geometricBounds = [y, x, y + h, x + w];",
        "  frame.contents = text;",
        "  frame.texts[0].pointSize = size;",
        "  frame.texts[0].leading = size * 1.25;",
        f"  try {{ frame.texts[0].appliedFont = app.fonts.itemByName(fontName); }} catch(e) {{}}",
        "  return frame;",
        "}",
        "function box(page, x, y, w, h) {",
        "  var r = page.rectangles.add();",
        "  r.geometricBounds = [y, x, y + h, x + w];",
        "  r.strokeWeight = 0.5;",
        "  return r;",
        "}",
        "function accentLine(page, x, y, w) {",
        "  var line = page.graphicLines.add();",
        "  line.geometricBounds = [y, x, y, x + w];",
        "  line.strokeWeight = 2;",
        "  try { line.strokeColor = app.colors.itemByName(accentColor); } catch(e) {}",
        "  return line;",
        "}",
    ]
    for i, slide in enumerate(deck.get("slides", [])):
        lines.append("var page = doc.pages.item(0);" if i == 0 else "var page = doc.pages.add();")
        title = esc(slide.get("title", ""))
        body = esc(slide.get("body", slide.get("subtitle", "")))
        if slide.get("type") == "cover":
            lines.append(f"addText(page, {title}, margin + 62, 360, 1200, 130, 56);")
            lines.append(f"addText(page, {body}, margin + 66, 505, 1000, 60, 22);")
            lines.append(f"box(page, 1280, 120, 460, 720);")
            lines.append(f"accentLine(page, margin + 62, 340, 120);")
        else:
            lines.append(f"addText(page, {title}, margin + 62, 110, 1300, 80, 34);")
            lines.append(f"addText(page, {body}, margin + 67, 230, 920, 650, 18);")
            lines.append(f"box(page, 1120, 230, 620, 520);")
            lines.append(f"accentLine(page, margin + 62, 95, 80);")
        lines.append(f"addText(page, {esc(str(i+1).zfill(2))}, 1920 - margin - 80, 1080 - margin - 20, 80, 40, 12);")
    return "\n".join(lines)
