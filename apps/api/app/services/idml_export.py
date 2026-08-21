"""IDML (InDesign Markup Language) export from deck JSON.

Generates a .idml file — a ZIP archive of XML files that Adobe InDesign
can open directly. No external dependencies; uses only Python stdlib.

The deck JSON from build_deck_json() is mapped to IDML spreads:
  - Each slide becomes a Spread with positioned TextFrames
  - Text content goes into Stories (one per text frame)
  - Cover slide: large title + subtitle
  - Content slides: title + body
  - Closing slide: title + body
"""
from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape as xml_escape


MIMETYPE = "application/vnd.adobe-indesign-idml-package"

# Page dimensions in points (1920×1080px at 72dpi = 1440×810pt)
PAGE_WIDTH = 1440.0
PAGE_HEIGHT = 810.0


def _hex_to_idml_color(hex_color: str) -> str:
    """Convert #RRGGBB to IDML color self reference name."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "1a1a1a"
    return f"Color/C={int(h[0:2],16)} M={int(h[2:4],16)} J={int(h[4:6],16)} N=0"


def _hex_to_rgb_props(hex_color: str) -> str:
    """Convert #RRGGBB to IDML RGB color properties XML."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "1a1a1a"
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    return (
        f'<Properties>'
        f'<ColorSpace type="enumeration">RGB</ColorSpace>'
        f'<ColorValue type="list">{r} {g} {b}</ColorValue>'
        f'</Properties>'
    )


# ─── XML file generators ────────────────────────────────────────────────

def _container_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<container version="1.0">\n'
        '  <rootfiles>\n'
        '    <rootfile full-path="designmap.xml" '
        'media-type="application/vnd.adobe-indesign-idml+xml"/>\n'
        '  </rootfiles>\n'
        '</container>\n'
    )


def _metadata_xml(project_name: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
        '  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
        '    <rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'      <dc:title><rdf:Alt><rdf:li xml:lang="x-default">{xml_escape(project_name)}</rdf:li></rdf:Alt></dc:title>\n'
        '      <dc:creator><rdf:Seq><rdf:li>BrandStack Studio</rdf:li></rdf:Seq></dc:creator>\n'
        '      <dc:format>application/vnd.adobe-indesign-idml-package</dc:format>\n'
        '    </rdf:Description>\n'
        '  </rdf:RDF>\n'
        '</x:xmpmeta>\n'
    )


def _designmap_xml(spread_files: list[str], story_files: list[str], story_ids: list[str]) -> str:
    spread_refs = "\n    ".join(
        f'<idPkg:Spread src="{f}" />' for f in spread_files
    )
    story_refs = "\n    ".join(
        f'<idPkg:Story src="{f}" />' for f in story_files
    )
    story_list = " ".join(story_ids)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<?aid style="50" type="document" readerVersion="6.0" featureSet="514" product="16.0(1)" ?>\n'
        '<Document xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        f'DOMVersion="16.0" Self="d" StoryList="{story_list}" '
        f'Name="BrandStack Deck" ZeroPoint="0 0" ActiveLayer="ucb" '
        'CMYKProfile="Coated FOGRA39 (ISO 12647-2:2004)" '
        'RGBProfile="sRGB IEC61966-2.1" SolidColorIntent="UseColorSettings" '
        'AfterBlendingIntent="UseColorSettings" DefaultImageIntent="UseColorSettings" '
        'RGBPolicy="PreserveEmbeddedProfiles" CMYKPolicy="CombinationOfPreserveAndSafeCmyk" '
        'AccurateLABSpots="false">\n'
        '  <idPkg:Graphic src="Resources/Graphic.xml" />\n'
        '  <idPkg:Fonts src="Resources/Fonts.xml" />\n'
        '  <idPkg:Styles src="Resources/Styles.xml" />\n'
        '  <idPkg:Preferences src="Resources/Preferences.xml" />\n'
        '  <idPkg:Tags src="XML/Tags.xml" />\n'
        '  <Layer Self="ucb" Name="Layer 1" Visible="true" Locked="false" '
        'IgnoreWrap="false" ShowGuides="true" LockGuides="false" UI="true" '
        'Expendable="true" Printable="true">\n'
        '    <Properties><LayerColor type="enumeration">LightBlue</LayerColor></Properties>\n'
        '  </Layer>\n'
        f'    {spread_refs}\n'
        f'    {story_refs}\n'
        '  <Section Self="ud4" Length="1" Name="" ContinueNumbering="true" '
        'IncludeSectionPrefix="false" Marker="" PageStart="ud3" SectionPrefix="" '
        'AlternateLayoutLength="1" AlternateLayout="A4 V">\n'
        '    <Properties><PageNumberStyle type="enumeration">Arabic</PageNumberStyle></Properties>\n'
        '  </Section>\n'
        '  <idPkg:BackingStory src="XML/BackingStory.xml" />\n'
        '  <idPkg:MasterSpread src="MasterSpreads/MasterSpread_ub4.xml" />\n'
        '</Document>\n'
    )


def _fonts_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Fonts xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="di2">\n'
        '  <FontFamily Self="di2a" Name="Georgia">\n'
        '    <Font Self="di2b" FontFamilyName="Georgia" Name="Georgia" PostScriptName="Georgia" '
        'FontStyleName="Regular" FontStyle="Regular" Status="Installed" />\n'
        '  </FontFamily>\n'
        '</idPkg:Fonts>\n'
    )


def _styles_xml(font_name: str = "Georgia") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Styles xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="di3">\n'
        '  <RootParagraphStyleGroup Self="di3a">\n'
        f'    <ParagraphStyle Self="ParagraphStyle/TitleStyle" Name="TitleStyle" '
        f'PointSize="48" Justification="LeftAlign" FontFamily="{font_name}" '
        f'FontStyleName="Bold" FontStyle="Bold" Leading="60" />\n'
        f'    <ParagraphStyle Self="ParagraphStyle/CoverTitleStyle" Name="CoverTitleStyle" '
        f'PointSize="64" Justification="CenterAlign" FontFamily="{font_name}" '
        f'FontStyleName="Bold" FontStyle="Bold" Leading="78" />\n'
        f'    <ParagraphStyle Self="ParagraphStyle/SubtitleStyle" Name="SubtitleStyle" '
        f'PointSize="22" Justification="LeftAlign" FontFamily="{font_name}" '
        f'FontStyleName="Regular" FontStyle="Regular" Leading="28" />\n'
        f'    <ParagraphStyle Self="ParagraphStyle/BodyStyle" Name="BodyStyle" '
        f'PointSize="18" Justification="LeftAlign" FontFamily="{font_name}" '
        f'FontStyleName="Regular" FontStyle="Regular" Leading="24" />\n'
        f'    <ParagraphStyle Self="ParagraphStyle/PageNumberStyle" Name="PageNumberStyle" '
        f'PointSize="12" Justification="RightAlign" FontFamily="{font_name}" '
        f'FontStyleName="Regular" FontStyle="Regular" Leading="14" />\n'
        '  </RootParagraphStyleGroup>\n'
        '  <RootCharacterStyleGroup Self="di3b">\n'
        '    <CharacterStyle Self="CharacterStyle/$ID/[No character style]" '
        'Name="[No character style]" />\n'
        '  </RootCharacterStyleGroup>\n'
        '</idPkg:Styles>\n'
    )


def _graphic_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Graphic xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="di4">\n'
        '</idPkg:Graphic>\n'
    )


def _preferences_xml(margin: float = 48.0) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Preferences xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="di5">\n'
        '  <DocumentPreference Self="di5a" '
        f'PageWidth="{PAGE_WIDTH}" PageHeight="{PAGE_HEIGHT}" '
        f'PageBinding="LeftToRight" MasterTextFlow="false" '
        f'PageOrientation="Landscape" PagesPerDocument="1" '
        f'MinimumPageHeight="1" MinimumPageWidth="1" />\n'
        '  <ViewPreference Self="di5b" '
        f'HorizontalMeasurementUnits="Points" VerticalMeasurementUnits="Points" />\n'
        '  <MarginPreference Self="di5c" '
        f'Top="{margin}" Bottom="{margin}" Left="{margin}" Right="{margin}" '
        f'ColumnCount="1" ColumnGutter="12" />\n'
        '</idPkg:Preferences>\n'
    )


def _master_spread_xml(margin: float = 48.0) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:MasterSpread xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="ub4" Name="A-Master" ItemTransform="1 0 0 1 0 0" '
        f'MasterSpreadType="Single" PageCount="1">\n'
        '  <Page Self="ub4pa" ItemTransform="1 0 0 1 0 0" '
        f'GeometricBounds="0 0 {PAGE_HEIGHT} {PAGE_WIDTH}" '
        f'MasterSpreadTransform="1 0 0 1 0 0" '
        f'PropertyOverride="appliedMaster:item-transform:bounds:bounds">\n'
        f'    <MarginPreference Top="{margin}" Bottom="{margin}" Left="{margin}" Right="{margin}" '
        f'ColumnCount="1" ColumnGutter="12" />\n'
        '  </Page>\n'
        '</idPkg:MasterSpread>\n'
    )


def _spread_xml(spread_self: str, slide: dict, story_ids: list[str],
                margin: float, page_num: int) -> str:
    """Generate a Spread XML for one slide.

    Text frames use [y1, x1, y2, x2] in points.
    """
    slide_type = slide.get("type", "content")
    title = slide.get("title", "")
    body = slide.get("body", slide.get("subtitle", ""))

    frames = []

    if slide_type == "cover":
        # Title frame: large, upper-left
        title_story = story_ids[0]
        frames.append(
            f'<TextFrame Self="tf{spread_self}a" ParentStory="{title_story}" '
            f'ItemTransform="1 0 0 1 0 0" '
            f'GeometricBounds="{margin + 30} {margin + 46} {margin + 130} {PAGE_WIDTH - 200}" '
            f'AppliedParagraphStyle="ParagraphStyle/TitleStyle" '
            f'ContentType="TextType" PreviousTextFrame="n" NextTextFrame="n" />\n'
        )
        # Subtitle frame
        if len(story_ids) > 1:
            sub_story = story_ids[1]
            frames.append(
                f'<TextFrame Self="tf{spread_self}b" ParentStory="{sub_story}" '
                f'ItemTransform="1 0 0 1 0 0" '
                f'GeometricBounds="{margin + 140} {margin + 50} {margin + 200} {PAGE_WIDTH - 250}" '
                f'AppliedParagraphStyle="ParagraphStyle/SubtitleStyle" '
                f'ContentType="TextType" PreviousTextFrame="n" NextTextFrame="n" />\n'
            )
    else:
        # Title frame: top
        title_story = story_ids[0]
        frames.append(
            f'<TextFrame Self="tf{spread_self}a" ParentStory="{title_story}" '
            f'ItemTransform="1 0 0 1 0 0" '
            f'GeometricBounds="{margin} {margin + 46} {margin + 80} {PAGE_WIDTH - 100}" '
            f'AppliedParagraphStyle="ParagraphStyle/TitleStyle" '
            f'ContentType="TextType" PreviousTextFrame="n" NextTextFrame="n" />\n'
        )
        # Body frame: below title
        if body and len(story_ids) > 1:
            body_story = story_ids[1]
            frames.append(
                f'<TextFrame Self="tf{spread_self}b" ParentStory="{body_story}" '
                f'ItemTransform="1 0 0 1 0 0" '
                f'GeometricBounds="{margin + 90} {margin + 50} {PAGE_HEIGHT - margin - 30} {PAGE_WIDTH - 250}" '
                f'AppliedParagraphStyle="ParagraphStyle/BodyStyle" '
                f'ContentType="TextType" PreviousTextFrame="n" NextTextFrame="n" />\n'
            )

    # Page number frame
    if len(story_ids) > 2:
        pn_story = story_ids[2]
        frames.append(
            f'<TextFrame Self="tf{spread_self}c" ParentStory="{pn_story}" '
            f'ItemTransform="1 0 0 1 0 0" '
            f'GeometricBounds="{PAGE_HEIGHT - margin - 20} {PAGE_WIDTH - margin - 60} '
            f'{PAGE_HEIGHT - margin} {PAGE_WIDTH - margin}" '
            f'AppliedParagraphStyle="ParagraphStyle/PageNumberStyle" '
            f'ContentType="TextType" PreviousTextFrame="n" NextTextFrame="n" />\n'
        )

    frames_xml = "        ".join(frames)

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Spread xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        f'DOMVersion="16.0" Self="{spread_self}" ItemTransform="1 0 0 1 0 0" '
        f'PageCount="1" PageOverride="appliedMaster:item-transform:bounds:bounds">\n'
        '  <Page Self="' + spread_self + 'pa" ItemTransform="1 0 0 1 0 0" '
        f'GeometricBounds="0 0 {PAGE_HEIGHT} {PAGE_WIDTH}" '
        f'MasterSpreadTransform="1 0 0 1 0 0" />\n'
        f'    {frames_xml}'
        '</idPkg:Spread>\n'
    )


def _story_xml(story_self: str, text: str, style_name: str = "BodyStyle") -> str:
    """Generate a Story XML with paragraph content."""
    # Split text into paragraphs
    paragraphs = text.split("\n") if text else [""]
    paras_xml = ""
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        paras_xml += (
            f'<ParagraphStyleRange AppliedParagraphStyle="ParagraphStyle/{style_name}">\n'
            f'  <CharacterStyleRange AppliedCharacterStyle="CharacterStyle/$ID/[No character style]">\n'
            f'    <Content>{xml_escape(para)}</Content>\n'
            f'  </CharacterStyleRange>\n'
            f'</ParagraphStyleRange>\n'
        )
    if not paras_xml:
        paras_xml = (
            f'<ParagraphStyleRange AppliedParagraphStyle="ParagraphStyle/{style_name}">\n'
            f'  <CharacterStyleRange AppliedCharacterStyle="CharacterStyle/$ID/[No character style]">\n'
            f'    <Content></Content>\n'
            f'  </CharacterStyleRange>\n'
            f'</ParagraphStyleRange>\n'
        )

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Story xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        f'DOMVersion="16.0" Self="{story_self}" AppliedTOCStyle="n" TrackChanges="false" '
        f'StoryTitle="$ID/" AppliedNamedGrid="n">\n'
        f'{paras_xml}'
        '</idPkg:Story>\n'
    )


def _tags_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:Tags xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="di6">\n'
        '</idPkg:Tags>\n'
    )


def _backing_story_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<idPkg:BackingStory xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging" '
        'DOMVersion="16.0" Self="di7" AppliedTOCStyle="n" TrackChanges="false" '
        'StoryTitle="$ID/" AppliedNamedGrid="n">\n'
        '  <ParagraphStyleRange AppliedParagraphStyle="ParagraphStyle/$ID/NormalParagraphStyle">\n'
        '    <CharacterStyleRange AppliedCharacterStyle="CharacterStyle/$ID/[No character style]">\n'
        '      <Content></Content>\n'
        '    </CharacterStyleRange>\n'
        '  </ParagraphStyleRange>\n'
        '</idPkg:BackingStory>\n'
    )


# ─── Main export function ───────────────────────────────────────────────

def export_idml(deck: dict) -> bytes:
    """Generate an IDML file from deck JSON.

    Returns bytes of the .idml ZIP archive.
    """
    style = deck.get("style", {})
    margin = float(style.get("margin", 48))
    font_name = style.get("font", "Georgia")
    accent = style.get("accent", "#1a1a1a")
    project_name = deck.get("project", "BrandStack Deck")
    slides = deck.get("slides", [])

    # Generate self IDs for spreads and stories
    # Each slide gets: 1 title story + 1 body/subtitle story + 1 page-number story
    spread_ids = []
    story_ids = []
    spread_files = []
    story_files = []

    for i in range(len(slides)):
        spread_id = f"u{200 + i * 10}"
        spread_ids.append(spread_id)
        spread_files.append(f"Spreads/Spread_{spread_id}.xml")

        # 3 stories per slide: title, body, page number
        for j in range(3):
            sid = f"u{300 + i * 10 + j}"
            story_ids.append(sid)
            story_files.append(f"Stories/Story_{sid}.xml")

    # Build the ZIP
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # 1. mimetype — MUST be first, uncompressed
        zf.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE, compress_type=zipfile.ZIP_STORED)

        # 2. META-INF
        zf.writestr("META-INF/container.xml", _container_xml())
        zf.writestr("META-INF/metadata.xml", _metadata_xml(project_name))

        # 3. designmap.xml
        zf.writestr("designmap.xml", _designmap_xml(spread_files, story_files, story_ids))

        # 4. Resources
        zf.writestr("Resources/Fonts.xml", _fonts_xml())
        zf.writestr("Resources/Styles.xml", _styles_xml(font_name))
        zf.writestr("Resources/Graphic.xml", _graphic_xml())
        zf.writestr("Resources/Preferences.xml", _preferences_xml(margin))

        # 5. Master spread
        zf.writestr("MasterSpreads/MasterSpread_ub4.xml", _master_spread_xml(margin))

        # 6. XML
        zf.writestr("XML/Tags.xml", _tags_xml())
        zf.writestr("XML/BackingStory.xml", _backing_story_xml())

        # 7. Spreads + Stories
        for i, slide in enumerate(slides):
            spread_id = spread_ids[i]
            slide_story_ids = story_ids[i * 3: i * 3 + 3]

            zf.writestr(
                f"Spreads/Spread_{spread_id}.xml",
                _spread_xml(spread_id, slide, slide_story_ids, margin, i + 1),
            )

            # Title story
            title_text = slide.get("title", "")
            title_style = "CoverTitleStyle" if slide.get("type") == "cover" else "TitleStyle"
            zf.writestr(
                f"Stories/Story_{slide_story_ids[0]}.xml",
                _story_xml(slide_story_ids[0], title_text, title_style),
            )

            # Body/subtitle story
            body_text = slide.get("body", slide.get("subtitle", ""))
            body_style = "SubtitleStyle" if slide.get("type") == "cover" else "BodyStyle"
            zf.writestr(
                f"Stories/Story_{slide_story_ids[1]}.xml",
                _story_xml(slide_story_ids[1], body_text, body_style),
            )

            # Page number story
            zf.writestr(
                f"Stories/Story_{slide_story_ids[2]}.xml",
                _story_xml(slide_story_ids[2], str(i + 1).zfill(2), "PageNumberStyle"),
            )

    return buf.getvalue()
