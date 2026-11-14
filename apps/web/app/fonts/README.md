# Studio fonts

These files are self-hosted through `next/font/local` in `app/layout.tsx`. Builds and browser visits do not fetch a font service.

## Editorial: Bitstream Charter

Regular, italic, bold, and bold italic WOFF2 files come from [Butterick's Charter package](https://practicaltypography.com/charter.html), version 210112. The files are unchanged. The original notice is preserved in [the Charter license](../../licenses/charter.txt). BITSTREAM CHARTER is a registered trademark of Bitstream Inc.

This is the freely distributable Bitstream edition, used as a documented substitute for the captured reference's `CharterITCStd-Regular`. It is not an extracted PDF font or a claim to ship the ITC edition.

## Functional: Merriweather Sans

Normal and italic variable fonts, weights 300–800, come from the [Google Fonts source](https://github.com/google/fonts/tree/main/ofl/merriweathersans), downloaded on 2026-11-14. Complete upstream TTFs were converted to WOFF2 with FontTools without subsetting or changing the outlines, character coverage, or weight range. The [SIL Open Font License](../../licenses/merriweather-sans.txt) is included.

The functional family is preloaded. Editorial faces load when used. Both families use `font-display: swap` and metric-adjusted local fallbacks. Mixed-language content can fall back to installed system glyphs.
