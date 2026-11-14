"""Searchable, paginated strategy PDFs with bundled Latin and CJK fonts."""
from __future__ import annotations

import io
import re
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, HRFlowable, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.models import OutputDocument, Project
from app.services.export_text import blocks, display_width


_FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
_INK = colors.HexColor("#111111")
_MUTED = colors.HexColor("#555555")
_RUST = colors.HexColor("#973E00")
_ORANGE = colors.HexColor("#EB6100")
_LINE = colors.HexColor("#DDDDDD")
_PDF_LOCK = threading.RLock()
_INLINE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__|\*([^*\n]+)\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)")


@lru_cache(maxsize=1)
def _register_fonts() -> None:
    families = {
        "StudioSerif": ["charter_regular.ttf", "charter_bold.ttf", "charter_italic.ttf", "charter_bold_italic.ttf"],
        "StudioSans": ["merriweather-sans-normal-400.ttf", "merriweather-sans-normal-600.ttf", "merriweather-sans-italic-400.ttf", "merriweather-sans-italic-600.ttf"],
    }
    for family, filenames in families.items():
        names = [family, family + "-Bold", family + "-Italic", family + "-BoldItalic"]
        for name, filename in zip(names, filenames):
            pdfmetrics.registerFont(TTFont(name, str(_FONTS / filename)))
        pdfmetrics.registerFontFamily(family, normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3])
    pdfmetrics.registerFont(TTFont("StudioCJK", str(_FONTS / "noto-sans-tc-regular.ttf")))
    pdfmetrics.registerFontFamily("StudioCJK", normal="StudioCJK", bold="StudioCJK", italic="StudioCJK", boldItalic="StudioCJK")
    # The supplemental subset retains spaces too: CJK line wrapping inserts
    # them between runs, and omitting them produces missing-glyph boxes.
    pdfmetrics.registerFont(TTFont("StudioSC", str(_FONTS / "noto-sans-sc-fallback.ttf")))
    pdfmetrics.registerFontFamily("StudioSC", normal="StudioSC", bold="StudioSC", italic="StudioSC", boldItalic="StudioSC")


def _text(text: str, font: str) -> str:
    """Escape all source markup and select an embedded fallback per glyph."""
    face = pdfmetrics.getFont(font).face
    coverage = getattr(face, "charToGlyph", None)
    fallbacks = [(name, pdfmetrics.getFont(name).face.charToGlyph) for name in ("StudioCJK", "StudioSC")]
    result: list[str] = []
    segment: list[str] = []
    current = font

    def flush() -> None:
        if segment:
            value = escape("".join(segment)).replace("\n", "<br/>")
            result.append(value if current == font else f'<font name="{current}">{value}</font>')
            segment.clear()

    for char in text:
        # Source text never becomes ReportLab XML, images, or file references.
        if ord(char) < 32 and char not in "\n\t":
            char = "\uFFFD"
        supported = ord(char) in coverage if coverage is not None else ord(char) < 128
        selected = font if supported else next((name for name, glyphs in fallbacks if ord(char) in glyphs), font)
        if selected != current:
            flush()
            current = selected
        segment.append(char)
    flush()
    return "".join(result)


def _inline(text: str, font: str) -> str:
    result: list[str] = []
    previous = 0
    for match in _INLINE.finditer(text):
        result.append(_text(text[previous:match.start()], font))
        bold = match[1] or match[2]
        if bold is not None:
            result.append(f"<b>{_inline(bold, font)}</b>")
        elif match[3] is not None:
            result.append(f"<i>{_inline(match[3], font)}</i>")
        elif match[4] is not None:
            result.append(f'<font name="Courier">{_text(match[4], "Courier")}</font>')
        else:
            label = _text(match[5], font)
            target = match[6].strip()
            if re.match(r"^(https?://|mailto:)", target, re.I) and not any(ord(char) < 32 for char in target):
                safe = escape(target, {'"': "&quot;"})
                result.append(f'<a href="{safe}" color="#973E00"><u>{label}</u></a>')
            else:
                result.append(label)
        previous = match.end()
    result.append(_text(text[previous:], font))
    return "".join(result)


def _paragraph(text: str, style: ParagraphStyle, *, literal: bool = False, bullet: str | None = None) -> Paragraph:
    if any(unicodedata.east_asian_width(char) in {"W", "F"} for char in text):
        style = ParagraphStyle(style.name + "-CJK", parent=style, wordWrap="CJK")
    rendered = _text(text, style.fontName) if literal else _inline(text, style.fontName)
    return Paragraph(rendered or "&#160;", style, bulletText=bullet)


def export_pdf(project: Project, outputs: list[OutputDocument]) -> bytes:
    # ReportLab's dynamic TTFont objects must not build different documents
    # concurrently. Keep the shared registry and subsetting state protected.
    with _PDF_LOCK:
        _register_fonts()
        return _build_pdf(project, outputs)


def _build_pdf(project: Project, outputs: list[OutputDocument]) -> bytes:
    parsed = [(output, blocks(output.content_markdown or "")) for output in outputs]
    wide = any(block.kind == "table" and max(map(len, block.rows)) >= 5 for _, content in parsed for block in content)
    page_size = landscape(A4) if wide else A4
    margin = 48
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=page_size, leftMargin=margin, rightMargin=margin,
        topMargin=76, bottomMargin=58, pageCompression=1,
        title=project.name, author="BrandStack Studio", subject="Brand strategy — studio export",
    )
    body = ParagraphStyle(
        "Body", fontName="StudioSans", fontSize=10.5, leading=16.5, textColor=_INK,
        spaceAfter=8, splitLongWords=1, allowWidows=0, allowOrphans=0,
    )
    title = ParagraphStyle("Title", parent=body, fontName="StudioSerif", fontSize=30, leading=36, spaceAfter=12, keepWithNext=True)
    subtitle = ParagraphStyle("Subtitle", parent=body, fontSize=9, leading=14, textColor=_MUTED, spaceAfter=16)
    output_title = ParagraphStyle("Output", parent=title, fontSize=22, leading=28, spaceBefore=18, spaceAfter=10)
    heading = ParagraphStyle("Heading", parent=body, fontName="StudioSerif", fontSize=17, leading=23, spaceBefore=14, spaceAfter=8, keepWithNext=True)
    small_heading = ParagraphStyle("Subheading", parent=heading, fontSize=14, leading=20)
    bullet = ParagraphStyle("List", parent=body, leftIndent=16, bulletIndent=0, bulletFontName="StudioSans", bulletFontSize=10.5, spaceAfter=5)
    quote = ParagraphStyle("Quote", parent=body, leftIndent=14, borderColor=_RUST, borderWidth=0.5, borderPadding=8, spaceBefore=6, spaceAfter=12)
    code = ParagraphStyle("Code", parent=body, fontName="Courier", fontSize=9, leading=13, backColor=colors.HexColor("#FFF3EC"), borderPadding=8, spaceBefore=6, spaceAfter=12)
    cell = ParagraphStyle("Cell", parent=body, fontSize=9, leading=14, spaceAfter=0, allowWidows=1, allowOrphans=1)
    header_cell = ParagraphStyle("TableHeader", parent=cell, fontName="StudioSans-Bold")

    story = [
        _paragraph(project.name, title, literal=True),
        _paragraph(f"Brand strategy / {project.project_type.title()} branding", subtitle, literal=True),
    ]
    if any(output.status == "draft" for output in outputs):
        story.append(_paragraph("Studio export · Includes private drafts", subtitle, literal=True))
    if not outputs:
        story.append(_paragraph("No saved outputs yet.", body, literal=True))

    for output, content in parsed:
        story.extend([CondPageBreak(120), _paragraph(output.title, output_title, literal=True)])
        if not content:
            story.append(_paragraph("No written content.", body, literal=True))
        number = 0
        for block in content:
            number = number + 1 if block.kind == "number" else 0
            if block.kind == "table":
                columns = max(map(len, block.rows))
                rows = [
                    [_paragraph(row[index] if index < len(row) else "", header_cell if row_index == 0 else cell) for index in range(columns)]
                    for row_index, row in enumerate(block.rows)
                ]
                widths = [doc.width / columns] * columns
                # A very long header must also be able to continue onto a new
                # page; repeating a header taller than the frame cannot fit.
                header_height = max(item.wrap(widths[index] - 16, doc.height)[1] for index, item in enumerate(rows[0]))
                table = LongTable(rows, colWidths=widths, repeatRows=1 if header_height + 24 < doc.height else 0, splitByRow=1, splitInRow=1, hAlign="LEFT")
                table.setStyle(TableStyle([
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FFF3EC")),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.6, _RUST),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.25, _LINE),
                ]))
                story.extend([Spacer(1, 6), table, Spacer(1, 12)])
            elif block.kind == "rule":
                story.append(HRFlowable(width="100%", thickness=0.5, color=_LINE, spaceBefore=8, spaceAfter=12))
            elif block.kind == "heading":
                story.append(_paragraph(block.text, heading if block.level <= 2 else small_heading))
            elif block.kind in {"bullet", "number"}:
                story.append(_paragraph(block.text, bullet, bullet="•" if block.kind == "bullet" else f"{number}."))
            elif block.kind == "quote":
                story.append(_paragraph(block.text, quote))
            elif block.kind == "code":
                # Preserve indentation while allowing long lines and blocks to
                # wrap and split, instead of overflowing a fixed-height frame.
                lines = block.text.expandtabs(4).splitlines()
                for line in lines or [""]:
                    indent = len(line) - len(line.lstrip(" "))
                    story.append(_paragraph("\u00A0" * indent + line[indent:], code, literal=True))
            else:
                story.append(_paragraph(block.text, body))

    header_name = ""
    for char in project.name:
        if display_width(header_name + char) > 65:
            header_name += "…"
            break
        header_name += char
    header_style = ParagraphStyle("PageHeader", parent=subtitle, fontSize=8, leading=11, spaceAfter=0)

    def page_chrome(canvas, document):
        canvas.saveState()
        width, height = document.pagesize
        header = _paragraph(header_name, header_style, literal=True)
        header.wrap(width - margin * 2 - 100, 28)
        header.drawOn(canvas, margin, height - 37)
        canvas.setFont("StudioSans", 8)
        canvas.setFillColor(_MUTED)
        canvas.drawRightString(width - margin, height - 34, "BrandStack Studio")
        canvas.setStrokeColor(_ORANGE)
        canvas.setLineWidth(0.6)
        canvas.line(margin, height - 49, width - margin, height - 49)
        canvas.setFillColor(_MUTED)
        canvas.drawString(margin, 30, "Brand strategy / Studio export")
        canvas.drawRightString(width - margin, 30, str(document.page))
        canvas.restoreState()

    doc.build(story, onFirstPage=page_chrome, onLaterPages=page_chrome)
    return buffer.getvalue()
