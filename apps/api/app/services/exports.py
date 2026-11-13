"""Editable documents and presentations with complete, paginated project content."""
import io
import re
from docx import Document
from docx.shared import Inches as DocxInches, Pt as DocxPt, RGBColor as DocxColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.section import WD_ORIENT
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.oxml.xmlchemy import OxmlElement as PptxElement
from sqlalchemy.orm import Session
from app.models import OutputDocument, Project
from app.services.deck import build_deck_json
from app.services.export_text import blocks, display_width, plain_inline

CJK_FONT = 'Arial Unicode MS'


def _docx_cjk(style):
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    fonts.set(qn('w:eastAsia'), CJK_FONT)
    fonts.attrib.pop(qn('w:eastAsiaTheme'), None)


def _pptx_cjk(font):
    east_asian = PptxElement('a:ea')
    east_asian.set('typeface', CJK_FONT)
    font._rPr.append(east_asian)


def _docx_inline(paragraph, text):
    pattern = re.compile(r'(\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`|\[([^\]]+)\]\(([^)]+)\))')
    previous = 0
    for match in pattern.finditer(text):
        paragraph.add_run(text[previous:match.start()])
        if match[5]:
            if re.match(r'^(https?:|mailto:)',match[6],re.I):
                from docx.opc.constants import RELATIONSHIP_TYPE
                link=OxmlElement('w:hyperlink');link.set(qn('r:id'),paragraph.part.relate_to(match[6],RELATIONSHIP_TYPE.HYPERLINK,is_external=True))
                run_xml=OxmlElement('w:r');properties=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'365B47');properties.append(color);run_xml.append(properties);text_xml=OxmlElement('w:t');text_xml.text=match[5];run_xml.append(text_xml);link.append(run_xml);paragraph._p.append(link)
            else: paragraph.add_run(match[5])
            previous=match.end();continue
        run = paragraph.add_run(match[2] or match[3] or match[4])
        run.bold = bool(match[2]); run.italic = bool(match[3])
        if match[4]: run.font.name = 'Courier New'
        previous = match.end()
    paragraph.add_run(text[previous:])


def export_docx(project: Project, outputs: list[OutputDocument]) -> bytes:
    doc = Document()
    section = doc.sections[0]
    section.page_width = DocxInches(8.5); section.page_height = DocxInches(11)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = DocxInches(1)
    if any(block.kind == 'table' and max(map(len, block.rows)) >= 5 for output in outputs for block in blocks(output.content_markdown)):
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = DocxInches(11); section.page_height = DocxInches(8.5)
    usable_width = (section.page_width - section.left_margin - section.right_margin) / 914400
    # Office's Latin font properties do not set the East Asian font. Without
    # this mapping a renderer can retain Unicode text yet paint blank glyphs.
    for name in ['Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3', 'Heading 4', 'List Bullet', 'List Number', 'Quote', 'Caption', 'Table Grid']:
        _docx_cjk(doc.styles[name])
    normal = doc.styles['Normal']
    normal.font.name = 'Arial'; normal.font.size = DocxPt(11)
    normal.font.color.rgb = DocxColor.from_string('202D28')
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = DocxPt(8)
    for name, size in [('Title',30),('Heading 1',20),('Heading 2',16),('Heading 3',13),('Heading 4',12)]:
        style = doc.styles[name]
        style.font.name = 'Georgia' if name in {'Title','Heading 1'} else 'Arial'
        style.font.size = DocxPt(size); style.font.color.rgb = DocxColor.from_string('202D28')
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.space_before = DocxPt(18)
        style.paragraph_format.space_after = DocxPt(8)
        fonts = style.element.rPr.find(qn('w:rFonts'))
        for attribute in list(fonts.attrib):
            if 'theme' in attribute.lower(): del fonts.attrib[attribute]
    border = doc.styles['Title'].element.pPr.find(qn('w:pBdr'))
    if border is not None: border.getparent().remove(border)
    subtitle = doc.styles['Subtitle']
    subtitle.font.name = 'Arial'; subtitle.font.color.rgb = DocxColor.from_string('666D65')
    subtitle.font.italic = False
    header = section.header.paragraphs[0]
    header.text = project.name
    header.style = doc.styles['Caption']
    header.runs[0].font.color.rgb = DocxColor.from_string('666D65')
    footer = section.footer.paragraphs[0]
    footer.alignment = 2
    field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'),'PAGE')
    page_run = OxmlElement('w:r'); page_text = OxmlElement('w:t'); page_text.text = '1'
    page_run.append(page_text); field.append(page_run); footer._p.append(field)
    doc.add_heading(project.name,0)
    doc.add_paragraph(f"Brand strategy / {project.project_type.title()} branding",'Subtitle')
    for output in outputs:
        doc.add_heading(output.title,1)
        for block in blocks(output.content_markdown):
            if block.kind == 'rule':
                continue
            if block.kind == 'table':
                columns = max(len(row) for row in block.rows)
                table = doc.add_table(rows=0, cols=columns)
                table.style = 'Table Grid'; table.autofit = False
                tbl_pr = table._tbl.tblPr
                table_width = tbl_pr.find(qn('w:tblW')); table_width.set(qn('w:w'),str(round(usable_width*1440))); table_width.set(qn('w:type'),'dxa')
                for column in table.columns: column.width = DocxInches(usable_width/columns)
                for row_index, row in enumerate(block.rows):
                    cells = table.add_row().cells
                    for index, cell in enumerate(cells):
                        cell.width = DocxInches(usable_width/columns)
                        props = cell._tc.get_or_add_tcPr()
                        margins = OxmlElement('w:tcMar')
                        for side in ['top','left','bottom','right']:
                            item=OxmlElement(f'w:{side}'); item.set(qn('w:w'),'100'); item.set(qn('w:type'),'dxa'); margins.append(item)
                        props.append(margins)
                        _docx_inline(cell.paragraphs[0], row[index] if index<len(row) else '')
                        if row_index == 0:
                            shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'EEEFE8');props.append(shade)
                            for item in cell.paragraphs[0].runs: item.bold=True
                    if row_index == 0:
                        repeat = OxmlElement('w:tblHeader'); table.rows[0]._tr.get_or_add_trPr().append(repeat)
                doc.add_paragraph()
                continue
            if block.kind == 'heading':
                paragraph = doc.add_paragraph(style=f'Heading {min(block.level+1,4)}')
            elif block.kind == 'bullet': paragraph = doc.add_paragraph(style='List Bullet')
            elif block.kind == 'number': paragraph = doc.add_paragraph(style='List Number')
            elif block.kind == 'quote': paragraph = doc.add_paragraph(style='Quote')
            else: paragraph = doc.add_paragraph()
            if block.kind == 'code':
                run=paragraph.add_run(block.text);run.font.name='Courier New';run.font.size=DocxPt(10)
            else: _docx_inline(paragraph,block.text)
    buffer=io.BytesIO(); doc.save(buffer); return buffer.getvalue()


def _hex_to_rgbcolor(value: str) -> RGBColor:
    value=value.lstrip('#')
    if not re.fullmatch(r'[0-9a-fA-F]{6}',value): value='202D28'
    return RGBColor.from_string(value.upper())


def export_pptx(project: Project, outputs: list[OutputDocument], template: str='strategy_deck', visual_style: str='editorial_minimal', db: Session | None=None) -> bytes:
    deck=build_deck_json(project,outputs,template,visual_style,db=db)
    style=deck['style']; accent=_hex_to_rgbcolor(style['accent']); font=style['font']
    prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
    paper=_hex_to_rgbcolor('#F7F7F2');ink=_hex_to_rgbcolor('#202D28');muted=_hex_to_rgbcolor('#666D65')
    def textbox(slide,text,left,top,width,height,size,color=ink,family='Arial',bold=False):
        shape=slide.shapes.add_textbox(Inches(left),Inches(top),Inches(width),Inches(height))
        frame=shape.text_frame;frame.word_wrap=True
        frame.margin_left=frame.margin_right=frame.margin_top=frame.margin_bottom=0
        paragraph=frame.paragraphs[0];paragraph.text=text;paragraph.font.size=Pt(size);paragraph.font.name=family;paragraph.font.bold=bold;paragraph.font.color.rgb=color
        _pptx_cjk(paragraph.font)
        return shape
    for index,item in enumerate(deck['slides']):
        slide=prs.slides.add_slide(prs.slide_layouts[6]);slide.background.fill.solid();slide.background.fill.fore_color.rgb=paper
        textbox(slide,project.name if display_width(project.name)<95 else f'{project.project_type.title()} branding',0.8,0.3,10.8,0.3,10,muted)
        textbox(slide,f'{index+1:02d} / {len(deck["slides"]):02d}',11.6,0.3,1,0.3,10,muted)
        if item['type']=='cover':
            title=item['title'];size=26 if display_width(title)>220 else 34 if display_width(title)>110 else 44
            textbox(slide,title,0.8,1.6,11.7,3.7,size,accent,font)
            textbox(slide,item.get('subtitle','Brand Strategy Direction'),0.8,5.7,11.5,0.8,20,muted)
            continue
        title=item['title'];title_size=18 if display_width(title)>220 else 24 if display_width(title)>110 else 30
        title_box=textbox(slide,title,0.8,0.95,11.7,1.7,title_size,accent,font)
        body=slide.shapes.add_textbox(Inches(0.8),Inches(2.7),Inches(11.7),Inches(4.1))
        frame=body.text_frame;frame.word_wrap=True;frame.margin_left=frame.margin_top=frame.margin_bottom=frame.margin_right=0
        paragraphs=[]
        number=0
        for block in blocks(item.get('body','')):
            if block.kind=='rule':continue
            if block.kind=='table':
                for row in block.rows: paragraphs.append(('  |  '.join(plain_inline(cell) for cell in row),'paragraph'))
            else:
                number=number+1 if block.kind=='number' else 0
                prefix='• ' if block.kind=='bullet' else f'{number}. ' if block.kind=='number' else ''
                paragraphs.append((prefix+plain_inline(block.text),block.kind))
        for paragraph_index,(text,kind) in enumerate(paragraphs):
            p=frame.paragraphs[0] if paragraph_index==0 else frame.add_paragraph()
            p.text=text;p.font.name='Arial';p.font.size=Pt(19 if kind=='heading' else 18);p.font.bold=kind=='heading';p.font.color.rgb=ink
            _pptx_cjk(p.font)
            p.space_after=Pt(6);p.line_spacing=1.1
        # Keep the complete source available for editing and accessibility.
        slide.notes_slide.notes_text_frame.text=item.get('body',item.get('subtitle',''))
    buffer=io.BytesIO();prs.save(buffer);return buffer.getvalue()
