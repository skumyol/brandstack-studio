# BrandStack Studio: Marc & Chantal design adaptation plan

The composition in this plan was superseded by the [16 November live-reference correction](marc-chantal-live-reference-2026-11-16.md). Use `DESIGN.md` for the current system.

Updated: 2026-11-14. Status: implemented and verified. See the [implementation and verification record](marc-chantal-implementation-2026-11-14.md). The specifications below retain the original plan and distinguish measured reference details from application adaptations.

## 1. Direction

Give BrandStack the reference's **serif-led editorial typography, white-and-black foundation, orange accents, pale pink, open spacing, rectangular media, and minimal surface treatment**. Use its soft orange/pink hero treatment on introductory screens, with quiet white surfaces for daily strategy work.

The supplied three-page Safari PDF establishes the rendered pairing of **Charter ITC Std Regular and Merriweather Sans Regular**, plus the core palette and desktop composition. All three pages were inspected visually and their fonts/colors extracted. See the [reference study](marc-chantal-reference-study-2026-11-14.md) and [measurement record](marc-chantal-reference-evidence-2026-11-14.json).

This is a proposed adaptation to a working product. Exact website CSS, mobile design, open-menu behavior, and motion remain unverified. PDF printing also leaves some missing media and clipped content; reproduce the observed design language, not those capture artifacts.

## 2. What changes in BrandStack

| Current | Proposed |
| --- | --- |
| Warm paper `#F7F7F2` and green ink `#202D28` | White canvas, near-black text, orange identity accent |
| Georgia display with Arial controls | Charter editorial type with Merriweather Sans functional type |
| Green story panel with decorative grid | Soft orange/coral/pink composition on authentication introduction |
| Rounded cards and light shadows | Flatter surfaces, fine rules, restrained corners, overlay shadows only |
| Repeated tinted control surfaces | Mostly white surfaces; selection shown with a clear marker, text weight, and a quiet tint |
| Small general-purpose document hierarchy | Serif output titles and section headings with a measured reading rhythm |

The existing compact Projects collection, separate Work / Brief / Outputs / Sources views, reachable composer, shared Radix/shadcn primitives, and AI Elements compositions provide the working structure. Restyle that structure without reopening the earlier broad UX redesign.

Use the actual worktree as the baseline. Existing uncommitted changes must be preserved. The [earlier plan](ui-redesign-plan-2026-11-13.md) and [implementation record](ui-implementation-2026-11-14.md) provide context; this proposal supersedes their visual recommendation to retain the green palette when implementation begins.

## 3. Typography specification

### Families and roles

- **Editorial:** Charter ITC Std Regular for page titles, output titles, document section headings, authentication introduction, and client-facing editorial links. Use natural letter spacing and regular weight. Replace the current very tight Georgia display tracking.
- **Functional:** Merriweather Sans for navigation, project rows, buttons, inputs, metadata, workflow steps, and long working copy. Use regular weight for reading and an available medium/semibold face for important controls.
- **Fallback:** Georgia for Charter while loading, and a system sans stack for Merriweather Sans. Use a suitable CJK fallback stack for mixed-language content; the PDF's language selectors alone do not establish a full multilingual system.

Obtain complete webfont files through an appropriate source before relying on the exact faces. Do not reuse embedded PDF subsets. If Charter ITC Std is unavailable, show a named substitute as an explicit approximation before broad migration. Load only the weights and styles used, provide usable fallbacks, and verify font loading does not shift controls.

### Product type scale

These are proposed application sizes informed by the reference's restrained 22:16:13 hierarchy, not recovered website CSS values.

| Role | Desktop | Mobile | Family / treatment |
| --- | --- | --- | --- |
| Introductory statement | 40–48px / 1.15 | 30–36px / 1.2 | Charter, regular; deliberate product adaptation |
| Page title | 30–32px / 1.2 | 26px / 1.25 | Charter, regular |
| Output title | 32–36px / 1.2 | 28px / 1.25 | Charter, regular |
| Document section | 22–24px / 1.35 | 20–22px / 1.35 | Charter, regular |
| Working/reading copy | 16px / 1.7 | 16px / 1.65 | Merriweather Sans, regular |
| Controls and navigation | 14px / 1.4 | 14–16px / 1.4 | Merriweather Sans |
| Supporting metadata | 12–13px / 1.5 | 12–13px / 1.5 | Merriweather Sans |

Keep mobile input text at least 16px. Keep long-form reading around 65–75 characters per line. Avoid all-caps section headings, excessive tracking, and large hero typography inside the active workspace. Preserve clear bold/italic emphasis in generated Markdown rather than forcing every text style to regular.

## 4. Color specification

Use these proposed studio tokens. Source distinctions are deliberate: measured PDF colors establish direction; the app adds readable interaction states.

| Token | Value | Role / basis |
| --- | --- | --- |
| Canvas / surface | `#FFFFFF` | Captured reference foundation |
| Ink | `#111111` | App adaptation of captured black for all ordinary text and dark controls |
| Secondary text | `#555555` | Captured secondary field text |
| Orange | `#EB6100` | Rounded PDF vector accent; brand details, markers, and orange action surfaces with dark text |
| Accent text | `#973E00` | Captured rust introduction; text links on white and focus ring |
| Pink | `#FFB5EF` | Sampled hero pink; introductory artwork and very limited highlights |
| Selected / quiet surface | `#FFF3EC` | New pale orange supporting selection, paired with a marker and label |
| Subtle separator | `#EEEEEE` | Captured fine section rule; decorative division only |
| Field border | `#767676` | New stronger boundary for necessary inputs and controls |
| Muted rule | `#C4C4C4` | Captured form rule; secondary nonessential divisions |

Keep existing success, warning, error, and information semantics explicit; align their surfaces and typography without turning every status orange. Preserve organization-controlled logo/color choices and deck style profiles separately from the studio theme.

Measured proposed color pairs: orange on white is about **3.36:1**, so it is unsuitable for small ordinary text; use rust on white (**6.99:1**) instead. Near-black on orange is **5.61:1** and secondary text on white is **7.46:1**. These calculations apply to the listed RGB tokens, not the color-managed PDF rendering.

Primary actions use near-black with white text. An occasional orange action uses near-black text. Selected workflow steps use the pale orange surface, rust marker, and a clear selected label. Hover and pressed states must remain distinguishable, and the focus ring uses rust with an offset. Keep gradients behind decorative or introductory content; forms and strategy text sit on solid surfaces.

## 5. Layout and components

- **Spacing:** keep the 4px base; use 8/12/16px within controls, 24/32px between working groups, and 48/64px on introductions. The portfolio's generous desktop margins inform alignment, but do not become fixed mobile padding or giant gaps in a workspace.
- **Surfaces:** white document and conversation areas, 1px rules, no shadows on normal collection rows. Start at 2px control corners and 4px composer/dialog corners; use modest shadows only for overlays. These corner values are product choices, not extracted reference values.
- **Navigation:** small, readable sans labels; a restrained underline for active views; a visible focus indicator. Retain direct access to common project actions rather than hiding the app behind a portfolio-style menu.
- **Project rows:** serif page heading, sans project names and metadata, clear column alignment, light row rules, a quiet hover surface, and rust link/arrow detail. Retain the collection's compact density and pagination.
- **Documents:** serif title/section hierarchy, sans body, underlined text links, quiet metadata, and clearly separated review actions. Avoid enclosing every section in a card.
- **Inputs:** bounded fields with persistent labels in working forms. The captured underline newsletter field can inform a simple introductory email field, but should not remove necessary form boundaries.
- **Artwork:** original abstract orange/coral/pink gradients for authentication or an introductory empty state. Client deliverables retain their own imagery. Do not copy the reference's logos, hero bitmap, or client artwork into BrandStack.
- **Motion:** 120–180ms control feedback and reduced-motion support. Do not infer scroll effects, video, or animated navigation from a still PDF.

## 6. Screen treatment

| Surface | Planned treatment |
| --- | --- |
| Projects | White canvas, Charter title, aligned compact rows, restrained controls, orange detail |
| Work | White reading area, sans controls/body, serif document headings, quiet workflow selection; no large gradient behind conversation text |
| Brief / Outputs | Editorial title hierarchy, readable measure, thin section rules, clear versions and review state |
| Authentication | Orange/pink abstract introduction with a solid white form panel; visible BrandStack wordmark |
| Settings / team | White sections, serif page headings, sans forms and rows, consistent error/pending states |
| Client review | Spacious editorial document composition, clear review controls, studio identity and organization branding kept accurate |
| Presentations | Apply typography and studio chrome while respecting project-specific deck styles and existing live controls |

## 7. Execution sequence

1. **Reference capture, complete for this plan:** inspect the three PDF pages, extract the two Latin fonts and palette, and record print limitations. Further mobile/menu captures would improve fidelity but do not block a reference-informed concept.
2. **Prepare a visual concept:** show Projects, Work, and Output/client review at desktop and mobile sizes using real BrandStack fixture content. Include a compact component strip for buttons, fields, tabs, dialogs, selection, focus, and errors. Show the chosen fonts and orange/pink treatment together before broad migration.
3. **Implement foundations:** add full font assets/loading in `apps/web/app/layout.tsx`; replace semantic tokens and shared classes in `app/globals.css`; update `DESIGN.md` to the selected specification. Inspect installed Next.js guidance before changing framework code, as required by `apps/web/AGENTS.md`.
4. **Restyle shared primitives:** update `components/ui/*`, shared buttons/fields/tabs, popovers, dialogs, tooltips, and the AI Elements composer/message surfaces. Preserve their existing interaction contracts.
5. **Apply to everyday work:** `components/TopNav.tsx`, `app/projects/page.tsx`, `components/MyWork.tsx`, `app/projects/[projectId]/page.tsx`, and `components/workspace/*`. Include `.display-title`, `.client-prose`, Markdown headings, hardcoded colors, selected workflow steps, browser selection, radius overrides, and shadows.
6. **Complete surrounding screens:** `components/AuthShell.tsx`, login/register routes, settings/organization components, client routes, and presenter controls. Companion InDesign styling and export-template restyling remain separate host/document verification tasks.
7. **Verify and consolidate:** review matching fixture screenshots and run the checks below; remove leftover green/Georgia styling where it belongs to studio chrome, while preserving client-specific identities.

## 8. Acceptance and verification

Review at 375, 768, 1280, and 1440px, plus a short mobile viewport and 200% zoom. Responsive arrangements are intentional BrandStack adaptations because the PDF contains no mobile capture.

- The application visibly follows the supplied reference's Charter/Merriweather pairing, neutral base, orange accents, pale pink artwork, flat surfaces, and editorial alignment.
- Every approximation and new product token is documented; there is no claim that PDF values establish exact website CSS.
- Text reaches 4.5:1 contrast and essential control boundaries/indicators reach 3:1 where required. Orange is not used for low-contrast small text on white. Status and selection remain understandable without color alone.
- Loading, empty, pending, failed, selected, disabled, hover, pressed, and focus states use the same system. Dialog and menu keyboard behavior remains intact.
- Long names and strategy content wrap without page-level overflow. Tables and code scroll within their own regions when necessary.
- Send, Stop, Save, and workflow completion remain reachable; view changes preserve drafts and ongoing responses.
- Project creation/filtering, workflow editing, output versions, sharing, client decisions, and organization-specific branding retain their current behavior.
- Font fallbacks work, reading is comfortable, and artwork does not compete with working text.

During implementation, run TypeScript and a production build from `apps/web`. Run affected existing browser specs, particularly `projects-compact`, `workspace-compact`, `chat-polish`, `workflow-editing`, `brief-output-polish`, `client-experience`, and settings coverage. Run the full suite once at consolidation. These checks are planned; this documentation task makes no claim that application tests or the visual migration have run.

## 9. Deliverables and next action

The reference study, font/color extraction record, and implementation are complete. The actual screens provide the reviewed visual concept. The implementation uses distributable Bitstream Charter as the documented substitute for the ITC edition, alongside self-hosted Merriweather Sans. Mobile reference and motion evidence remain optional fidelity improvements.

The implementation updates application source and the active `DESIGN.md`. The final production build, TypeScript check, 199 browser tests, and 42 visual states passed. No deployment or client export-template migration was performed.
