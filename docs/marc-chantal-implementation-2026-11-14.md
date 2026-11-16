# Marc & Chantal visual adaptation

Historical record. The public composition and palette were corrected after inspecting the live site on 16 November; see the [current live-reference record](marc-chantal-live-reference-2026-11-16.md).

Implemented on 2026-11-14 from the [reference study](marc-chantal-reference-study-2026-11-14.md) and [design plan](marc-chantal-design-plan-2026-11-14.md).

## Result

BrandStack now uses a white canvas, near-black text, orange identity details, rust links and focus indicators, pale orange selection, and orange/coral/pink introductory artwork. Typography pairs Charter editorial headings with Merriweather Sans controls and reading text. Ordinary cards and project rows are flat; controls have 2px corners and surfaces have 4px corners.

The changes cover entry, authentication, Projects, the workspace, output reading, settings, client review, and shared presentation chrome. Shared theme tokens also style menus, popovers, dialogs, tooltips, and AI Elements. Documents and conversations retain white reading surfaces. Existing organization branding and deck profiles remain independent.

## Typography and assets

Six local WOFF2 files are loaded through `next/font/local`, with no runtime font-service dependency. Merriweather Sans has complete normal and italic variable fonts. Charter has regular, italic, bold, and bold italic faces.

The editorial font is **Bitstream Charter**, a documented substitute for the PDF's ITC edition. The files are full webfonts from the distributable Charter package, not extracted PDF subsets. [Font provenance](../apps/web/app/fonts/README.md), the [Charter notice](../apps/web/licenses/charter.txt), and the [Merriweather Sans license](../apps/web/licenses/merriweather-sans.txt) are included.

## Implementation

- `apps/web/app/layout.tsx` loads fonts and exposes the editorial/functional variables.
- `apps/web/app/globals.css` defines the palette, typography, corner scale, surface rules, selection, focus states, composer boundaries, and original abstract gradient artwork. Markdown heading styles explicitly take precedence over renderer utilities.
- `components/TopNav.tsx`, Projects, and workspace views apply the editorial hierarchy while keeping the compact working layout.
- `components/AuthShell.tsx` introduces the gradient story panel and a compact mobile identity header. Entry and the favicon use the same identity colors.
- Shared buttons, tabs, textareas, dialogs, output reading, and client review follow the system. Custom client colors continue to take precedence in the portal wrapper.
- `DESIGN.md` records the implemented direction and accessibility choices. Existing regression tests use current labels and workflow navigation while preserving their underlying save, failure, and draft-retention checks.

Rust is used instead of vivid orange for small text on white. Near-black/white actions and stronger field boundaries provide readable, visible controls. Semantic error, warning, and success states remain distinct.

## Verification

- TypeScript: passed.
- Optimized production build: passed.
- Focused Projects/workspace browser coverage: 16 passed.
- Focused account, brief recovery, and branding coverage after refreshing stale selectors: 34 passed.
- Final full browser run: **199 passed**, one worker, 1.7 minutes.
- Expanded visual checks: **42 states passed**, with no page errors or horizontal overflow. Conversation headings use the intended regular weight and the composer stays in the viewport.

Browser regression verification uses the built app on port 4568 and the existing Chromium test suite, with a temporary configuration setting the test base URL and output directory. The repository's runner configuration is unchanged. The development app remains available at `http://localhost:4567`.

The full run uses one worker, matching the repository's CI concurrency. Real API tests use the existing local API on port 9876. The temporary production server was stopped after verification; the development app remains running.

## Visual evidence

Screenshots and the machine-readable layout record are stored in the user's design-artifact directory:

`/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-2026-11-14/`

The visual fixtures use Morrow House strategy content and cover entry, login, Projects, Work, output reading, client review, and settings. Desktop/mobile layout checks do not substitute for real-device keyboard or assistive-technology verification. No deployment or export-template migration was performed.

## Completion record

Implementation and verification are complete. TypeScript, the optimized production build, and `git diff --check` pass. The full suite passes with its normal 30-second test timeout.

The seven visual fixtures were checked at 375×812, 768×1024, 1280×800, 1440×900, 375×667, and 720×450. The final viewport uses device scale factor 2 as an enlarged-layout simulation, not a claim of manual browser-zoom testing.

Selected screenshots:

- [Desktop Projects](/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-2026-11-14/projects-1440x900.png)
- [Desktop Work](/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-2026-11-14/work-1440x900.png)
- [Mobile output reading](/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-2026-11-14/output-375x667.png)
- [Desktop login](/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-2026-11-14/login-1440x900.png)
- [Client review](/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/marc-chantal-2026-11-14/client-1440x900.png)
