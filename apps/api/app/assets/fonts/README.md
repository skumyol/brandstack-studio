# PDF export fonts

PDF generation uses bundled TrueType fonts. ReportLab embeds document subsets, including Chinese glyphs, so downloads do not depend on a font service or fonts installed on the recipient's machine. The API container already copies these resources with `app/`.

- **Bitstream Charter:** regular, italic, bold, and bold italic, converted from the same complete [Charter 210112 distribution](https://practicaltypography.com/charter.html) used by the web app. See `charter-license.txt`. BITSTREAM CHARTER is a registered trademark of Bitstream Inc. This is the documented substitute for the reference's ITC edition.
- **Merriweather Sans:** full normal and italic faces at weights 400 and 600, instantiated from the web app's [Google Fonts variable fonts](https://github.com/google/fonts/tree/main/ofl/merriweathersans). See `merriweather-sans-OFL.txt`.
- **Noto Sans TC:** regular, weight 400, instantiated from [the Google Fonts source](https://github.com/google/fonts/tree/main/ofl/notosanstc), downloaded 2026-11-14. This supplies embedded Chinese and other missing glyphs. See `noto-sans-tc-OFL.txt`.
- **Noto Sans SC fallback:** weight 400 from [Google Fonts](https://github.com/google/fonts/tree/main/ofl/notosanssc), downloaded 2026-11-14. Glyphs missing from the TC font, plus the spaces required by line wrapping, are retained to add Simplified Chinese coverage without duplicating the full CJK font. See `noto-sans-sc-OFL.txt`.

FontTools was used to convert WOFF2 to TTF, instantiate static weights, and produce the supplemental SC subset; it is not a runtime dependency. The Latin and TC character sets are retained in full. The original notices are included alongside the assets. Do not use the reference PDF's subset fonts as replacements.
