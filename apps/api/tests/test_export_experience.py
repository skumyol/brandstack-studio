import io
import json
import subprocess
from types import SimpleNamespace
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import pytest
from docx import Document
from pptx import Presentation
from app.services.deck import build_deck_json
from app.services.exports import export_docx, export_pptx
from app.services.idml_export import export_idml
from app.services.export_text import paginate_markdown
from app.services.indesign import generate_idjs


def fixture_project():
    return SimpleNamespace(name='Morrow House / 北京', project_type='hotel', style_profile_id=None)


def fixture_output(content=None):
    return SimpleNamespace(title='A considered welcome',output_type='positioning',status='reviewed',content_markdown=content or '# Our promise\n\nA **personal** welcome.\n\n| Territory | Expression |\n| --- | --- |\n| Local | Neighbourhood knowledge |\n\n1. Listen first\n2. Respond personally')


@pytest.mark.parametrize('content',[
    ('A considered welcome to the neighbourhood. '*120)+'FINAL SENTINEL',
    ('本地文化与好奇心交织，让每位旅客在城市中找到归属。'*140)+'最终段落',
    'x'*6000,
])
def test_deck_paginates_without_losing_content(content):
    project=fixture_project();output=fixture_output(content)
    deck=build_deck_json(project,[output])
    body_slides=deck['slides'][1:-1]
    assert len(body_slides)>1
    assert ''.join(slide['body'] for slide in body_slides)==content
    assert all(len(slide['body'])<=1000 for slide in body_slides)
    ppt=Presentation(io.BytesIO(export_pptx(project,[output])))
    notes=''.join(slide.notes_slide.notes_text_frame.text for slide in list(ppt.slides)[1:-1])
    assert notes==content
    with ZipFile(io.BytesIO(export_idml(deck))) as archive:
        texts=[''.join(ET.fromstring(archive.read(name)).itertext()) for name in archive.namelist() if name.startswith('Stories/')]
        assert content[-10:] in ''.join(texts)


def test_word_contains_real_headings_lists_and_tables():
    document=Document(io.BytesIO(export_docx(fixture_project(),[fixture_output()])))
    assert len(document.tables)==1
    assert document.tables[0].cell(0,0).text=='Territory'
    assert any(paragraph.style.name=='Heading 2' and paragraph.text=='Our promise' for paragraph in document.paragraphs)
    assert any(paragraph.style.name=='List Number' and paragraph.text=='Listen first' for paragraph in document.paragraphs)
    assert '**personal**' not in '\n'.join(paragraph.text for paragraph in document.paragraphs)
    assert any(run.bold and run.text=='personal' for paragraph in document.paragraphs for run in paragraph.runs)


def test_bilingual_office_exports_have_east_asian_fonts_and_room_for_wide_tables():
    content = '# 命名方向\n\n| ID | English | 中文 | Rationale | 理由 | Risk |\n|---|---|---|---|---|---|\n| A | Harbour | 港畔 | Local life | 鄰里生活 | Check / 查核 |'
    document = Document(io.BytesIO(export_docx(fixture_project(), [fixture_output(content)])))
    assert document.sections[0].page_width > document.sections[0].page_height
    from docx.oxml.ns import qn
    for name in ('Normal', 'Heading 1', 'Table Grid'):
        assert document.styles[name].element.rPr.rFonts.get(qn('w:eastAsia')) == 'Arial Unicode MS'
    presentation = Presentation(io.BytesIO(export_pptx(fixture_project(), [fixture_output(content)])))
    paragraphs = [p for slide in presentation.slides for shape in slide.shapes if shape.has_text_frame for p in shape.text_frame.paragraphs if p.text]
    assert any('中文' in p.text for p in paragraphs)
    for paragraph in paragraphs:
        assert paragraph._p.pPr.defRPr.find('{http://schemas.openxmlformats.org/drawingml/2006/main}ea').get('typeface') == 'Arial Unicode MS'


def test_slide_headings_stay_with_their_explanation():
    content=('An opening direction. '*20)+'\n\n## The opportunity\n\n'+('A distinctive idea. '*20)
    pages=paginate_markdown(content,max_lines=7)
    assert ''.join(pages)==content
    assert all(not page.rstrip().endswith('## The opportunity') for page in pages)


@pytest.mark.parametrize('format',['docx','pptx','idml','pdf'])
def test_unicode_project_names_download_safely(client,auth_headers,format):
    project=client.post('/projects',json={'name':'北京酒店 / Morrow House'},headers=auth_headers).json()
    response=client.post(f"/projects/{project['id']}/exports/{format}",headers=auth_headers)
    assert response.status_code==200
    assert "filename*=UTF-8''" in response.headers['content-disposition']
    assert '%E5%8C%97%E4%BA%AC' in response.headers['content-disposition']
    assert response.content.startswith(b'%PDF-' if format == 'pdf' else b'PK')


def test_idml_style_names_are_escaped_as_valid_xml():
    deck=build_deck_json(fixture_project(),[fixture_output()])
    deck['style']['font']='Studio "Display" & Serif'
    with ZipFile(io.BytesIO(export_idml(deck))) as archive:
        for name in archive.namelist():
            if name.endswith('.xml'): ET.fromstring(archive.read(name))


def test_long_idml_decks_have_unique_objects_and_resolvable_story_references():
    output=fixture_output(('A complete direction. '*400)+'Last idea retained.')
    deck=build_deck_json(fixture_project(),[output])
    assert len(deck['slides'])>10
    with ZipFile(io.BytesIO(export_idml(deck))) as archive:
        roots={name:ET.fromstring(archive.read(name)) for name in archive.namelist() if name.endswith('.xml')}
        identifiers=[item.attrib['Self'] for root in roots.values() for item in root.iter() if 'Self' in item.attrib]
        assert len(identifiers)==len(set(identifiers))
        stories={item.attrib['Self'] for root in roots.values() for item in root.findall('Story')}
        frames=[]
        for name,root in roots.items():
            if name.startswith('Spreads/'):
                spread=root.find('Spread');assert spread is not None
                assert spread.find('Page') is not None
                frames.extend(spread.findall('TextFrame'))
        for frame in frames:
            assert frame.attrib['ParentStory'] in stories
            assert len(frame.findall('./Properties/PathGeometry/GeometryPathType/PathPointArray/PathPointType'))==4
        for reference in roots['designmap.xml']:
            if 'src' in reference.attrib:assert reference.attrib['src'] in roots
        assert roots['designmap.xml'].find('Section').attrib['PageStart']=='page_1'


def test_bilingual_indesign_script_executes_with_literal_text_and_brand_style():
    # Execute the actual generated JS against the small DOM surface it uses.
    # This catches broken JS/escaping and frame construction, while native
    # InDesign is still required to prove fonts, shaping and overset behavior.
    content = '# 命名方向 / Naming\n\n港畔 / Harbour House\n\n繁體中文：鄰里與旅客相遇。\n\n简体中文：让旅客发现本地生活。\n\nA "quoted" idea with a \\ path.\n\nEnd / 終章'
    deck = build_deck_json(fixture_project(), [fixture_output(content)])
    deck['style'].update(font='Studio "Serif"', accent='#B08D57')
    script = generate_idjs(deck)
    harness = r'''
const vm = require('node:vm');
let input = '';
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', () => {
  const pages = [], colors = [];
  const makePage = () => {
    const frames = [];
    const page = {frames, textFrames: {add() {
      const text = {};
      const frame = {texts: {item() {return text;}}, text, overflows: false};
      frames.push(frame); return frame;
    }}};
    pages.push(page); return page;
  };
  const doc = {documentPreferences: {}, viewPreferences: {},
    colors: {add(value) { colors.push(value); return value; }},
    pages: {item() { return pages[0] || makePage(); }, add: makePage}, recompose() {}};
  const app = {documents: {add() {return doc;}}, fonts: {item(name) {return name;}}};
  const enums = new Proxy({}, {get: (_, key) => key});
  vm.runInNewContext(input, {require(name) {
    if (name !== 'indesign') throw new Error(name);
    return {app, MeasurementUnits: enums, RulerOrigin: enums, ColorModel: enums, ColorSpace: enums};
  }});
  process.stdout.write(JSON.stringify({pages, colors, preferences: doc.documentPreferences}));
});
'''
    result = subprocess.run(['node', '-e', harness], input=script, text=True, capture_output=True, timeout=10, check=True)
    rendered = json.loads(result.stdout)
    assert len(rendered['pages']) == len(deck['slides'])
    frames = [frame for page in rendered['pages'] for frame in page['frames']]
    text = '\n'.join(frame['contents'] for frame in frames)
    for expected in ('港畔 / Harbour House', '繁體中文：鄰里與旅客相遇。', '简体中文：让旅客发现本地生活。', 'A "quoted" idea with a \\ path.', 'End / 終章'):
        assert expected in text
    assert all(frame['text']['appliedFont'] == 'Studio "Serif"' for frame in frames)
    assert rendered['colors'][0]['colorValue'] == [176, 141, 87]
    assert rendered['preferences']['pageWidth'] == '1440pt'
    assert all(len(page['frames']) == 3 for page in rendered['pages'])


EXPORT_FORMATS=['markdown','docx','pptx','idml','deck-json','indesign','pdf']


def test_studio_exports_include_private_drafts_but_client_review_omits_them(client,auth_headers):
    # Export scope decision: exports are a studio tool and include every output,
    # private drafts too. Client review links only ever show shared work.
    project=client.post('/projects',json={'name':'Morrow House'},headers=auth_headers).json()
    outputs=f"/projects/{project['id']}/outputs"
    shared=client.post(outputs,json={'title':'Shared direction','output_type':'positioning','content_markdown':'SHARED SENTINEL'},headers=auth_headers).json()
    client.patch(f"/outputs/{shared['id']}/status",json={'status':'reviewed'},headers=auth_headers).raise_for_status()
    client.post(outputs,json={'title':'Private draft','output_type':'positioning','content_markdown':'PRIVATE SENTINEL'},headers=auth_headers).raise_for_status()
    exported=client.post(f"/projects/{project['id']}/exports/markdown",headers=auth_headers)
    assert exported.status_code==200
    assert 'SHARED SENTINEL' in exported.text and 'PRIVATE SENTINEL' in exported.text
    access=client.post(f"/projects/{project['id']}/client-access",json={'role':'commenter'},headers=auth_headers).json()
    review=client.get(f"/client/{access['token']}")
    assert review.status_code==200
    assert 'SHARED SENTINEL' in review.text and 'PRIVATE SENTINEL' not in review.text


@pytest.mark.parametrize('format',EXPORT_FORMATS)
def test_exports_require_studio_sign_in_not_a_client_review_token(client,auth_headers,format):
    project=client.post('/projects',json={'name':'Morrow House'},headers=auth_headers).json()
    access=client.post(f"/projects/{project['id']}/client-access",json={'role':'commenter'},headers=auth_headers).json()
    url=f"/projects/{project['id']}/exports/{format}"
    assert client.post(url).status_code==401
    assert client.post(url,headers={'Authorization':f"Bearer {access['token']}"}).status_code==401
    assert client.post(f"{url}?token={access['token']}").status_code==401
