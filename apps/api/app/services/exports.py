import io

from docx import Document
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

from app.models import OutputDocument, Project
from app.services.deck import VISUAL_STYLES


def export_docx(project: Project, outputs: list[OutputDocument]) -> bytes:
    doc = Document()
    doc.add_heading(project.name, 0)
    doc.add_paragraph(f"Brand Strategy Export — {project.project_type}")

    for output in outputs:
        doc.add_heading(output.title, level=1)
        for paragraph in output.content_markdown.split("\n"):
            if paragraph.strip():
                doc.add_paragraph(paragraph)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _hex_to_rgbcolor(hex_color: str) -> RGBColor:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "1a1a1a"
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def export_pptx(project: Project, outputs: list[OutputDocument],
                template: str = "strategy_deck",
                visual_style: str = "editorial_minimal") -> bytes:
    """Generate a PPTX presentation from project outputs.

    Uses 16:9 widescreen layout. Each output becomes a slide with
    title + body content. Visual style drives font and accent color.
    """
    style = VISUAL_STYLES.get(visual_style, VISUAL_STYLES["editorial_minimal"])
    font_name = style.get("font", "Georgia")
    accent = _hex_to_rgbcolor(style.get("accent", "#1a1a1a"))

    prs = Presentation()
    prs.slide_width = Inches(13.333)  # 16:9 widescreen
    prs.slide_height = Inches(7.5)

    # Cover slide
    cover_layout = prs.slide_layouts[6]  # blank layout
    cover = prs.slides.add_slide(cover_layout)
    cover_title = cover.shapes.add_textbox(Inches(0.8), Inches(2.5), Inches(11), Inches(1.5))
    tf = cover_title.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = project.name
    p.font.size = Pt(44)
    p.font.bold = True
    p.font.name = font_name
    p.font.color.rgb = accent

    cover_sub = cover.shapes.add_textbox(Inches(0.8), Inches(4.0), Inches(10), Inches(0.8))
    tf2 = cover_sub.text_frame
    tf2.word_wrap = True
    p2 = tf2.paragraphs[0]
    p2.text = "Brand Strategy Direction"
    p2.font.size = Pt(22)
    p2.font.name = font_name

    # Content slides
    for output in outputs:
        slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank

        # Title
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(12), Inches(1))
        tf = title_box.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = output.title
        p.font.size = Pt(32)
        p.font.bold = True
        p.font.name = font_name
        p.font.color.rgb = accent

        # Accent line (thin rectangle)
        line = slide.shapes.add_shape(
            1,  # MSO_SHAPE.RECTANGLE
            Inches(0.5), Inches(1.3), Inches(2), Pt(3)
        )
        line.fill.solid()
        line.fill.fore_color.rgb = accent
        line.line.fill.background()

        # Body
        body_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.6), Inches(12), Inches(5.5))
        tf = body_box.text_frame
        tf.word_wrap = True

        lines = output.content_markdown.split("\n")
        para_idx = 0
        for line_text in lines:
            line_text = line_text.strip()
            if not line_text:
                continue
            if para_idx == 0:
                p = tf.paragraphs[0]
            else:
                p = tf.add_paragraph()
            para_idx += 1
            # Strip markdown headers for clean text
            clean = line_text.lstrip("#").lstrip("*").lstrip("-").strip()
            p.text = clean
            p.font.size = Pt(18)
            p.font.name = font_name
            p.space_after = Pt(8)

    # Closing slide
    closing = prs.slides.add_slide(prs.slide_layouts[6])
    closing_title = closing.shapes.add_textbox(Inches(0.8), Inches(2.5), Inches(11), Inches(1))
    tf = closing_title.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Next Steps"
    p.font.size = Pt(40)
    p.font.bold = True
    p.font.name = font_name
    p.font.color.rgb = accent

    closing_body = closing.shapes.add_textbox(Inches(0.8), Inches(3.8), Inches(10), Inches(2))
    tf = closing_body.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Review, refine, approve, and prepare client-facing design development."
    p.font.size = Pt(20)
    p.font.name = font_name

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()
