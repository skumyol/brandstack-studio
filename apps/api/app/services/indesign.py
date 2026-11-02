"""InDesign UXP scripts using explicit points and editable text frames.

DOM setup follows Adobe's UXP document changes recipe:
https://developer.adobe.com/indesign/uxp/resources/recipes/document-changes/
"""
import json
import re
from app.services.export_text import blocks, display_width, plain_inline


def esc(value:str)->str:
    return json.dumps(value or '',ensure_ascii=True)


def generate_idjs(deck:dict)->str:
    style=deck.get('style',{});font=style.get('font','Georgia');accent=style.get('accent','#202D28')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}',accent):accent='#202D28'
    margin=max(36,min(100,float(style.get('margin',48))))
    lines=[
        '// BrandStack Studio - InDesign UXP layout draft',
        'var { app, MeasurementUnits, RulerOrigin, ColorModel, ColorSpace } = require("indesign");',
        'var doc = app.documents.add();',
        'doc.documentPreferences.facingPages = false;',
        "doc.documentPreferences.pageWidth = '1440pt';",
        "doc.documentPreferences.pageHeight = '810pt';",
        'doc.viewPreferences.horizontalMeasurementUnits = MeasurementUnits.points;',
        'doc.viewPreferences.verticalMeasurementUnits = MeasurementUnits.points;',
        'doc.viewPreferences.rulerOrigin = RulerOrigin.pageOrigin;',
        f'var fontName = {esc(font)};',
        f'var accentHex = {esc(accent)};',
        'var accent = doc.colors.add({name:"Studio accent",model:ColorModel.process,space:ColorSpace.RGB,colorValue:[parseInt(accentHex.slice(1,3),16),parseInt(accentHex.slice(3,5),16),parseInt(accentHex.slice(5,7),16)]});',
        'function addText(page, text, x, y, width, height, size, colored) {',
        '  var frame = page.textFrames.add();',
        '  frame.geometricBounds = [y,x,y+height,x+width];',
        '  frame.contents = text.replace(/\\n/g,"\\r");',
        '  frame.texts.item(0).pointSize = size;',
        '  frame.texts.item(0).leading = size*1.3;',
        '  if(colored) frame.texts.item(0).fillColor = accent;',
        '  try { frame.texts.item(0).appliedFont = app.fonts.item(fontName); } catch(e) {}',
        '  doc.recompose();',
        '  while(frame.overflows && size>12) {size-=1;frame.texts.item(0).pointSize=size;frame.texts.item(0).leading=size*1.3;doc.recompose();}',
        '  return frame;',
        '}',
    ]
    for index,slide in enumerate(deck.get('slides',[])):
        lines.append('var page = doc.pages.item(0);' if index==0 else 'var page = doc.pages.add();')
        title=slide.get('title','');cover=slide.get('type')=='cover'
        size=24 if display_width(title)>220 else 32 if display_width(title)>110 else 48 if cover else 36
        lines.append(f'addText(page,{esc(title)},{margin},{170 if cover else margin},{1440-margin*2},{350 if cover else 160},{size},true);')
        raw=slide.get('body',slide.get('subtitle',''))
        content=[]
        for block in blocks(raw):
            if block.kind=='rule':continue
            if block.kind=='table':content.extend(' | '.join(plain_inline(cell) for cell in row) for row in block.rows)
            else:content.append(('• ' if block.kind=='bullet' else '')+plain_inline(block.text))
        body='\n\n'.join(content)
        lines.append(f'addText(page,{esc(body)},{margin},{560 if cover else margin+190},{1440-margin*2},{100 if cover else 810-margin*2-230},{24 if cover else 18},false);')
        lines.append(f'addText(page,{esc(str(index+1).zfill(2))},{1440-margin-80},{810-margin},80,24,12,false);')
    lines.append('doc.recompose();')
    return '\n'.join(lines)
