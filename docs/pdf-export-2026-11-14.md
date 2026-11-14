# Direct PDF export

Implemented 2026-11-14. Open a project, then choose **Outputs → Export → PDF**. The browser downloads `brandstack_export.pdf` directly.

## Behavior

PDF is a searchable document containing the project's saved outputs, in the same scope as Word and Markdown. Deck template and visual-style settings apply to presentation formats rather than this document. Private drafts are included, and the export dialog retains its inclusion notice. Sign-in and project access are required; client review tokens do not grant export access.

The document uses Charter headings, Merriweather Sans text, white pages, and orange/rust details. Fonts are embedded, including Traditional Chinese and supplemental Simplified Chinese glyphs, so generated files do not depend on fonts installed on the recipient's machine. Font sources and licenses live in `apps/api/app/assets/fonts/`.

Headings, emphasis, links, lists, quotes, code, and tables are rendered from the existing Markdown block parser. Long paragraphs, unbroken text, and tall table cells continue across pages. Table headers repeat. Documents use A4 portrait, switching to landscape for tables with five or more columns. Each page has a project header and page number.

## Implementation

- `apps/api/app/services/pdf_export.py`: document layout, font fallback, pagination, and embedded font subsets using ReportLab 5.1.0. Shared dynamic font state is protected during concurrent document generation.
- `apps/api/app/routers/exports.py`: `POST /projects/{project_id}/exports/pdf`, with the existing project access check, PDF media type, and safe Unicode download filename.
- `apps/web/components/workspace/OutputLibrary.tsx`: PDF download action, pending state, duplicate-request guard, and inline failure/retry behavior.
- `apps/web/components/workspace/ExportHistoryList.tsx`: display label for PDF entries.
- `apps/api/pyproject.toml` / `uv.lock`: locked runtime dependency. The existing API container copies the bundled fonts with `app/`; no additional native rendering libraries are required.

Source text is escaped before entering paragraph markup. Only permitted web/mail links become annotations; source HTML, images, and local-file references are rendered as text. Generation does not retrieve remote assets.

## Verification

- **63 API tests passed:** PDF content, metadata, embedded fonts, both Chinese scripts, long text, table pagination, safe links, concurrent exports, empty documents, Unicode filenames, private draft inclusion, authentication, and studio permissions.
- **18 browser tests passed:** real PDF downloads at 375px and 1440px, loading/duplicate-request behavior, PDF failure/retry, and existing output regressions. Downloaded files were parsed again to verify both Chinese scripts and the absence of missing-glyph null characters.
- **Production frontend build and TypeScript passed** in an isolated copy. The tested PDF menu, history-label, and new browser-spec files matched the working source by content comparison.
- **Production API image built successfully.** `scripts/check_api_container.py` passed for all seven bilingual export endpoints, Secure/HttpOnly sign-in, packaged resources, unprivileged font/data access, real streaming, and checkpoint recovery after restart.
- Actual PDFs were rendered and inspected, including a bilingual document and a continuation page of a long table. `git diff --check` and `uv lock --check` passed.

The browser run used a disposable API container on port 9878 and an isolated production frontend on port 4570 to avoid interference from active development reloads. Paid AI integration tests were not needed for PDF generation and were not run. These checks do not constitute a deployment.

Targeted API command, from `apps/api`:

```sh
uv run pytest tests/test_pdf_export.py tests/test_export_experience.py tests/test_studio_permissions.py -q
```

Targeted browser files are `apps/web/e2e/pdf-export.spec.ts` and `apps/web/e2e/qa-output.regression-1.spec.ts`.
