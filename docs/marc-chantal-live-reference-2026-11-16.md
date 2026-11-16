# Marc & Chantal — reference study and BrandStack design direction

Inspected https://www.marc-chantal.com/ and https://www.marc-chantal.com/about/ in visible Chrome after the user completed the Cloudflare challenge, 16 November 2026. This live inspection supersedes the composition assumptions in the 14 November PDF study and implementation. The earlier implementation borrowed the font pairing and colors but retained a generic split hero and boxed project example; that missed the reference's main visual character.

## Observed in the browser

| Element | Live measurement / behavior |
| --- | --- |
| Desktop canvas | White, with full-width imagery and neutral gray section bands |
| Header | Fixed, 100px high at 1200px viewport; transparent over the opening artwork, white after scrolling |
| Content margins | 90px at 1200px viewport, approximately 7.5% each side |
| Identity | Orange serif wordmark with a circular symbol, positioned at the left margin |
| Menu | Small serif “menu” with three fine lines; a white panel opens from the right, approximately half the desktop width, over a darkened page |
| Menu links | Merriweather Sans, 42px/52px, regular weight |
| Homepage opening | Muted, autoplaying orange/pink abstract video, full width, approximately viewport height minus a 150px caption band |
| Caption / section titles | Charter ITC Std regular, 22px/28px; caption orange, ordinary titles black |
| About introduction | Charter ITC Std regular, 36px/42px; italic supporting introduction 22px/32px |
| Brand orange | Computed `rgb(235,97,0)` = `#EB6100` |
| Gray editorial bands | `#EEEEEE`; flat sections, open image/text arrangements |
| Body typography | Merriweather Sans for functional copy and metadata; serif editorial copy and titles |
| Small titles | Approximately 16px serif, metadata approximately 13px sans |

Loaded font families were verified from `document.fonts`: Charter ITC Std and Merriweather Sans. Measurements come from computed styles and element bounds, not guessed from screenshots. Menu layout and mobile rendering were inspected separately. The reference has occasional mobile crowding; BrandStack does not reproduce that defect.

## Current implementation — independent BrandStack identity

The user clarified that adopting a style and typography does not authorize reproducing distinctive brand artwork. The first live-site revision recreated the orange/pink orb banner and echoed the reference's wordmark composition too closely. That approach was removed.

- The homepage now opens with BrandStack's own product headline, typographic hierarchy, explanatory copy, and account links on white. It has no image banner, orbs, gradients, autoplay, or artwork controls.
- The wordmark is black Charter with an original orange stack of offset paper rectangles placed before the name. The circular suffix symbol was removed.
- Login and registration use white, open layouts with underlined form fields. The decorative artwork band was removed.
- Retained the editorial serif/sans pairing, generous whitespace, neutral gray sections, and fine rules. Orange is an accent rather than a reproduced visual composition.
- The public menu retains its accessible keyboard behavior. Workspace controls and export functionality are unchanged by this correction.

The locally hosted Bitstream Charter remains a licensed substitute for Charter ITC Std. No reference assets or proprietary font binaries are bundled.

## Verification of the earlier revision

- TypeScript: passed.
- Existing Chromium coverage: 39 passed across account recovery, project pagination/responsiveness, client review, and the mobile entry page.
- New public navigation coverage: 3 passed at 375px, 768px, and 1440px, including Escape/focus return, section links, and account navigation.
- Desktop and mobile screenshots inspected for entry, sign-in, menu, and project collection. No JavaScript page errors or horizontal overflow in the entry/sign-in checks.
- Optimized production build: passed in an isolated source copy, including TypeScript and static page generation. Its temporary Turbopack root points at the repository so linked dependencies resolve; the project configuration is unchanged.

The browser tests use mocked API responses for these UI flows; this correction does not claim new live backend or PDF-generation verification. Existing PDF support is documented in `docs/pdf-export-2026-11-14.md`.

Visual evidence, browser measurements, and before/after screenshots are stored outside source control at:

`/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-live-2026-11-16/`

Key files: `home-top.png`, `home-full.png`, `home-mobile.png`, `about.png`, `menu.png`, `home-evidence.json`, `top-evidence.json`, `studio-before.png`, `studio-after.png`, `login-before.png`, `login-after.png`, `studio-menu-after.png`, `studio-mobile-after.png`.

## Independent-identity correction verification

TypeScript and the optimized production build passed. Eight focused browser checks passed for menu navigation, keyboard dismissal/focus return, mobile entry, and login/registration validation and failure recovery. Homepage and sign-in screenshots were inspected at 375px, 768px, and 1440px with no horizontal overflow. The earlier screenshots above are historical evidence and do not represent the current entry design. Current visual evidence is stored at:

`/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/brandstack-independent-2026-11-16/`
