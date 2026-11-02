"""Editable IDML packages with explicit geometry and package cross-references.

Structure follows Adobe's IDML File Format Specification: package wrappers
contain actual Spread/Story objects; frames point to stories, and paragraphs
end in Br elements. Native InDesign verification remains a separate check.
"""
from __future__ import annotations
import io
import re
import zipfile
from xml.etree import ElementTree as ET
from app.services.export_text import blocks, display_width, plain_inline

MIMETYPE='application/vnd.adobe-indesign-idml-package'
PAGE_WIDTH=1440.0
PAGE_HEIGHT=810.0
NS='http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging'
ET.register_namespace('idPkg',NS)


def element(parent, tag, **attributes):
    return ET.SubElement(parent,tag,{key:str(value) for key,value in attributes.items()})


def package(kind):
    return ET.Element(f'{{{NS}}}{kind}',{'DOMVersion':'16.0'})


def xml(root):
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def text_frame(parent, identifier, story, x, y, width, height):
    frame=element(parent,'TextFrame',Self=identifier,ParentStory=story,PreviousTextFrame='n',NextTextFrame='n',ContentType='TextType',ItemLayer='studio_layer',ItemTransform=f'1 0 0 1 {x} {y}',FillColor='Swatch/None',StrokeColor='Swatch/None',StrokeWeight=0,AppliedObjectStyle='ObjectStyle/$ID/[None]')
    geometry=element(element(frame,'Properties'),'PathGeometry')
    points=element(element(geometry,'GeometryPathType',PathOpen='false'),'PathPointArray')
    for px,py in [(0,0),(width,0),(width,height),(0,height)]:
        pair=f'{px} {py}'
        element(points,'PathPointType',Anchor=pair,LeftDirection=pair,RightDirection=pair)
    preference=element(frame,'TextFramePreference',TextColumnCount=1,TextColumnFixedWidth=width,UseFixedColumnWidth='false',FirstBaselineOffset='AscentOffset',VerticalJustification='TopAlign')
    insets=element(element(preference,'Properties'),'InsetSpacing',type='list')
    for _ in range(4): element(insets,'ListItem',type='unit').text='0'


def story_xml(identifier,text,style,point_size=None,markdown=False):
    root=package('Story')
    story=element(root,'Story',Self=identifier,AppliedTOCStyle='n',TrackChanges='false',StoryTitle='$ID/',AppliedNamedGrid='n')
    element(story,'StoryPreference',OpticalMarginAlignment='false',FrameType='TextFrameType',StoryOrientation='Horizontal',StoryDirection='LeftToRightDirection')
    paragraphs=[]
    if markdown:
        for block in blocks(text):
            if block.kind=='rule':continue
            if block.kind=='table':
                paragraphs.extend(('  |  '.join(plain_inline(cell) for cell in row),'BodyStyle') for row in block.rows)
            else: paragraphs.append((('• ' if block.kind=='bullet' else '')+plain_inline(block.text),'BodyHeadingStyle' if block.kind=='heading' else style))
    else: paragraphs=[(line,style) for line in text.splitlines()] or [('',style)]
    for content,paragraph_style in paragraphs:
        paragraph=element(story,'ParagraphStyleRange',AppliedParagraphStyle=f'ParagraphStyle/{paragraph_style}')
        attributes={'AppliedCharacterStyle':'CharacterStyle/$ID/[No character style]'}
        if point_size:attributes['PointSize']=point_size
        characters=element(paragraph,'CharacterStyleRange',**attributes)
        element(characters,'Content').text=content
        element(characters,'Br')
    return xml(root)


def styles_xml(font):
    root=package('Styles')
    paragraphs=element(root,'RootParagraphStyleGroup',Self='paragraph_styles')
    for name,size,face,color in [('$ID/[No paragraph style]',18,'Regular','Color/StudioInk'),('TitleStyle',36,'Regular','Color/StudioAccent'),('CoverTitleStyle',48,'Regular','Color/StudioAccent'),('SubtitleStyle',24,'Regular','Color/StudioInk'),('BodyStyle',18,'Regular','Color/StudioInk'),('BodyHeadingStyle',20,'Bold','Color/StudioInk'),('PageNumberStyle',12,'Regular','Color/StudioInk')]:
        style=element(paragraphs,'ParagraphStyle',Self=f'ParagraphStyle/{name}',Name=name,PointSize=size,FontStyle=face,FillColor=color,SpaceAfter=8,Justification='LeftAlign')
        properties=element(style,'Properties')
        element(properties,'AppliedFont',type='string').text=font
        element(properties,'Leading',type='unit').text=str(size*1.3)
    characters=element(root,'RootCharacterStyleGroup',Self='character_styles')
    element(characters,'CharacterStyle',Self='CharacterStyle/$ID/[No character style]',Name='$ID/[No character style]')
    objects=element(root,'RootObjectStyleGroup',Self='object_styles')
    element(objects,'ObjectStyle',Self='ObjectStyle/$ID/[None]',Name='$ID/[None]',FillColor='Swatch/None',StrokeColor='Swatch/None',StrokeWeight=0,AppliedParagraphStyle='ParagraphStyle/$ID/[No paragraph style]')
    return xml(root)


def export_idml(deck:dict)->bytes:
    style=deck.get('style',{});font=style.get('font','Georgia')
    margin=max(36,min(100,float(style.get('margin',48))))
    accent=style.get('accent','#202D28').lstrip('#')
    if not re.fullmatch(r'[a-fA-F0-9]{6}',accent):accent='202D28'
    slides=deck.get('slides',[])
    files={}
    fonts=package('Fonts');family=element(fonts,'FontFamily',Self='studio_font_family',Name=font)
    for index,face in enumerate(['Regular','Bold']):
        element(family,'Font',Self=f'studio_font_{index}',FontFamilyName=font,Name=font,FontStyleName=face,FontStyle=face,Status='Installed')
    files['Resources/Fonts.xml']=xml(fonts)
    files['Resources/Styles.xml']=styles_xml(font)
    graphic=package('Graphic')
    element(graphic,'Swatch',Self='Swatch/None',Name='None',ColorEditable='false',ColorRemovable='false',Visible='true')
    for name,value in [('Black','0 0 0'),('Paper','255 255 255'),('StudioInk','32 45 40'),('StudioAccent',' '.join(str(int(accent[i:i+2],16)) for i in (0,2,4)))]:
        element(graphic,'Color',Self=f'Color/{name}',Name=name,Model='Process',Space='RGB',ColorValue=value)
    files['Resources/Graphic.xml']=xml(graphic)
    preferences=package('Preferences')
    element(preferences,'DocumentPreference',PageWidth=PAGE_WIDTH,PageHeight=PAGE_HEIGHT,FacingPages='false',PagesPerDocument=max(1,len(slides)))
    element(preferences,'ViewPreference',HorizontalMeasurementUnits='Points',VerticalMeasurementUnits='Points')
    files['Resources/Preferences.xml']=xml(preferences)
    master=package('MasterSpread');spread=element(master,'MasterSpread',Self='ub4',Name='A-Master',NamePrefix='A',BaseName='Master',PageCount=1,ItemTransform='1 0 0 1 0 0')
    element(spread,'Page',Self='master_page',GeometricBounds=f'0 0 {PAGE_HEIGHT} {PAGE_WIDTH}',ItemTransform='1 0 0 1 0 0',Name='A',AppliedMaster='n')
    files['MasterSpreads/MasterSpread_ub4.xml']=xml(master)
    files['XML/Tags.xml']=xml(package('Tags'))
    backing=package('BackingStory');backing_story=element(backing,'Story',Self='backing_story');backing_paragraph=element(backing_story,'ParagraphStyleRange',AppliedParagraphStyle='ParagraphStyle/BodyStyle');backing_characters=element(backing_paragraph,'CharacterStyleRange',AppliedCharacterStyle='CharacterStyle/$ID/[No character style]');element(backing_characters,'Content');element(backing_characters,'Br')
    files['XML/BackingStory.xml']=xml(backing)
    document=ET.Element('Document',{'DOMVersion':'16.0','Self':'d','Name':deck.get('project','Brand strategy'),'ActiveLayer':'studio_layer','ZeroPoint':'0 0'})
    layer=element(document,'Layer',Self='studio_layer',Name='Brand strategy',Visible='true',Locked='false',Printable='true',IgnoreWrap='false',ShowGuides='true',LockGuides='false',UI='true',Expendable='true')
    element(element(layer,'Properties'),'LayerColor',type='enumeration').text='LightBlue'
    references=[('Graphic','Resources/Graphic.xml'),('Fonts','Resources/Fonts.xml'),('Styles','Resources/Styles.xml'),('Preferences','Resources/Preferences.xml'),('Tags','XML/Tags.xml'),('MasterSpread','MasterSpreads/MasterSpread_ub4.xml'),('BackingStory','XML/BackingStory.xml')]
    stories=[]
    for index,slide in enumerate(slides):
        spread_id=f'spread_{index+1}';page_id=f'page_{index+1}'
        story_ids=[f'story_{index+1}_{role}' for role in ['title','body','number']]
        stories.extend(story_ids)
        root=package('Spread');spread=element(root,'Spread',Self=spread_id,PageCount=1,ItemTransform='1 0 0 1 0 0',BindingLocation=0,AllowPageShuffle='true',ShowMasterItems='true')
        page=element(spread,'Page',Self=page_id,Name=str(index+1),GeometricBounds=f'0 0 {PAGE_HEIGHT} {PAGE_WIDTH}',ItemTransform='1 0 0 1 0 0',AppliedMaster='ub4',MasterPageTransform='1 0 0 1 0 0')
        element(page,'MarginPreference',Top=margin,Bottom=margin,Left=margin,Right=margin,ColumnCount=1,ColumnGutter=12)
        title=slide.get('title','');cover=slide.get('type')=='cover'
        text_frame(spread,f'frame_{index+1}_title',story_ids[0],margin,170 if cover else margin,PAGE_WIDTH-2*margin,350 if cover else 160)
        text_frame(spread,f'frame_{index+1}_body',story_ids[1],margin,560 if cover else margin+190,PAGE_WIDTH-2*margin,100 if cover else PAGE_HEIGHT-margin*2-230)
        text_frame(spread,f'frame_{index+1}_number',story_ids[2],PAGE_WIDTH-margin-80,PAGE_HEIGHT-margin,80,24)
        filename=f'Spreads/Spread_{spread_id}.xml';files[filename]=xml(root);references.append(('Spread',filename))
        body=slide.get('body',slide.get('subtitle',''))
        size=24 if display_width(title)>220 else 32 if display_width(title)>110 else None
        for identifier,text,paragraph_style,markdown in [(story_ids[0],title,'CoverTitleStyle' if cover else 'TitleStyle',False),(story_ids[1],body,'SubtitleStyle' if cover else 'BodyStyle',not cover),(story_ids[2],str(index+1).zfill(2),'PageNumberStyle',False)]:
            filename=f'Stories/Story_{identifier}.xml';files[filename]=story_xml(identifier,text,paragraph_style,size if identifier==story_ids[0] else None,markdown);references.append(('Story',filename))
    document.set('StoryList',' '.join(stories))
    for kind,path in references:element(document,f'{{{NS}}}{kind}',src=path)
    if slides:element(document,'Section',Self='main_section',Length=len(slides),ContinueNumbering='true',PageStart='page_1',IncludeSectionPrefix='false',SectionPrefix='')
    content=xml(document)
    end=content.index(b'?>')+2
    files['designmap.xml']=content[:end]+b'\n<?aid style="50" type="document" readerVersion="6.0" featureSet="514" product="16.0(1)"?>\n'+content[end:]
    container=ET.Element('container',{'version':'1.0'});roots=element(container,'rootfiles')
    # Rootfile references use the packaging manifest convention, independent of XML ids.
    element(roots,'rootfile',**{'full-path':'designmap.xml','media-type':'application/vnd.adobe.indesign-idml+xml'})
    files['META-INF/container.xml']=xml(container)
    metadata=ET.Element('{adobe:ns:meta/}xmpmeta');rdf=element(metadata,'{http://www.w3.org/1999/02/22-rdf-syntax-ns#}RDF');description=element(rdf,'{http://www.w3.org/1999/02/22-rdf-syntax-ns#}Description');element(description,'{http://purl.org/dc/elements/1.1/}title').text=deck.get('project','Brand strategy');files['META-INF/metadata.xml']=xml(metadata)
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('mimetype',MIMETYPE,compress_type=zipfile.ZIP_STORED)
        for name,data in files.items():archive.writestr(name,data)
    return buffer.getvalue()
