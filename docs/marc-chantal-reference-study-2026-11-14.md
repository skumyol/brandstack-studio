# Marc & Chantal reference study

Historical PDF study. See the [16 November live inspection and correction](marc-chantal-live-reference-2026-11-16.md) for current measured layout, typography, and implementation evidence.

Date: 2026-11-14. Reference: [marc-chantal.com](https://www.marc-chantal.com/).

## Evidence and scope

The user supplied a three-page Safari print export: [Marc & Chantal | Branding Agency & Artisans of Change.pdf](</Users/skumyol/Desktop/Marc & Chantal | Branding Agency & Artisans of Change.pdf>). It was created on 2026-11-14 at 12:46 Hong Kong time. All three pages were rendered and visually inspected; embedded font names, text sizes, text colors, and vector fills were extracted.

This PDF supersedes the earlier access-only findings. Cloudflare still prevented live browsing, but the supplied capture now establishes a useful visual direction. The [extraction record](marc-chantal-reference-evidence-2026-11-14.json) contains the source hash and page-level measurements.

PDF measurements describe the captured rendering, not necessarily the original CSS declarations. Safari print headers, dates, URLs, page numbers, and their San Francisco font are excluded from the site analysis.

## 1. Typography

| Role observed | Embedded font | Evidence |
| --- | --- | --- |
| Section headings and introduction | `CharterITCStd-Regular` | Page 1 introduction and client section; page 2 Insight and News headings; page 3 newsletter heading |
| Editorial links and smaller titles | `CharterITCStd-Regular` | Page 2 article title; page 3 project titles, footer links, form text |
| Supporting copy and metadata | `MerriweatherSans-Regular` | Page 2 categories; page 3 dates and newsletter description; page 1 EN selector |
| Chinese / Japanese navigation glyphs | `PingFangHK-Semibold` / `HiraginoSans-W7` | Page 1 language choices; these do not establish site-wide CJK type rules |

The main pairing is **Charter ITC Std + Merriweather Sans**. Charter carries much more of the editorial interface than a display-only heading font. The site capture favors regular weight, sentence case, natural proportions, and underlined editorial links. The readable headings are restrained in size; the large hero image supplies the visual impact.

Measured type tiers are 12.4033pt for section headings, 9.0206pt for smaller serif text, and 7.3292pt for sans supporting text. Their ratio is approximately 22:16:13. A common print scale would produce those CSS sizes, but the original pixel sizes are not confirmed. Do not paste PDF point sizes into the application stylesheet.

Only the regular Latin faces are established by this capture. Other weight/style choices in BrandStack are application adaptations and need their own full webfont files. Embedded PDF subsets are evidence, not production font assets.

## 2. Color observations

| Observed role | Value | Measurement / qualification |
| --- | --- | --- |
| Main canvas and work areas | `#FFFFFF` | PDF vector fills, all pages |
| Main editorial text | `#000000` | Extracted text colors, all pages |
| Secondary field text | `#555555`, `#4A4A4A` | Page 3 newsletter field and Submit |
| Fine form rule | `#C4C4C4` | Page 3 vector fill |
| Quiet section rule | approximately `#EEEEEE` | Page 3 vector fill, rounded to 8-bit RGB |
| Orange accent | approximately `#EB6100` | Page 1 vector indicator; raw PDF RGB rounded to 8-bit |
| Rust introduction text | `#973E00` | Page 1 extracted introduction color |
| Hero pink | `#FFB5EF` | Dominant flat pink sampled from page 1 rendered image |
| Hero orange-red | e.g. `#FF3400` | Repeated sample within page 1 gradient, not a single solid brand swatch |

The hero is a soft, enlarged orange/red/coral-to-pink image field. It is not a small decorative button gradient. White and black dominate the content area, with orange used sparingly for identity details. Colors within project images and client logos are separate from the site's interface palette.

Raw PDF vector values and rendered image pixels use different color representations; their hex values should not be mistaken for confirmed website CSS. The plan uses the measured palette as a practical starting point and labels application-specific additions.

## 3. Composition and visual language

- **Page 1:** near-full-width, tall abstract hero, identity area at upper left, compact language/menu controls at upper right, followed by a white introduction and generous space before the client section.
- **Page 2:** a four-column by three-row collection of muted client logos. An Insight section pairs a large rectangular image on the left with an editorial link and small category text on the right. News and Press follows.
- **Page 3:** three project/news columns with serif titles and sans dates, then a white footer with a newsletter block, a thin underline-style email field, small social icons, legal links, and a compact identity mark.
- Content aligns to common left and right edges. The visible inner left gutter is about 9.1% of the captured website width. This is a composition ratio, not a mobile breakpoint rule.
- The captured interface uses rectangular images, minimal enclosing surfaces, fine rules, small icons, and text links. It does not rely on raised cards or prominent shadows.
- Hierarchy comes from serif/sans contrast, image scale, alignment, and generous section gaps. It is not based on heavy bold type or many colored panels.

## 4. Print limitations

The capture contains missing/blank media, a white identity block, carousel content clipped at the page edge, and pagination that creates large blank regions. These may be consequences of print, lazy loading, or capture timing. They must not be copied as intended spacing, empty states, or an invisible wordmark.

The PDF does not establish mobile reflow, the open menu, hover/focus behavior, animation, video behavior, sticky navigation, or the appearance of interior pages. These remain unobserved. They do not prevent planning the core type/color direction; BrandStack should use its existing functional responsive and keyboard behavior until more evidence is available.

## 5. Design translation for BrandStack

Use Charter for page and document titles and Merriweather Sans for functional controls, metadata, and readable working copy. Move the studio interface toward white, near-black, orange, and pale pink. Preserve the serif-led editorial character and clean alignment. Use the soft orange/pink field on authentication or introductory surfaces, where it can have room; keep documents and conversations on white.

Translate the portfolio's open compositions into compact working screens: flatter project rows, restrained separators, quieter navigation, readable outputs, and minimal shadows. Preserve visible selected states and bounded inputs even where the reference uses an underline-only field.

See the [updated implementation plan](marc-chantal-design-plan-2026-11-14.md) for the actual tokens, type scale, file map, and sequence.

## Sources

- [User-supplied PDF](</Users/skumyol/Desktop/Marc & Chantal | Branding Agency & Artisans of Change.pdf>), pages 1–3: primary visual and font/color evidence.
- [Extraction record](marc-chantal-reference-evidence-2026-11-14.json): font names, PDF text sizes/colors, vector fill colors, and file hash.
- [Requested website](https://www.marc-chantal.com/): source identified by the PDF; live interaction inspection remained blocked.

No application implementation was changed by this study.
