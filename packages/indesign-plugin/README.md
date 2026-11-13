# BrandStack Studio — InDesign panel

An implemented UXP panel for a customer's licensed InDesign 18.5+ installation.
The developer machine does not need InDesign. Deployment is outside this work.

Transport, document-editing behavior, rendered controls and the real backend
round trip are tested locally. Native UXP loading, font shaping and undo still
need a pilot in InDesign; a browser/DOM double cannot establish those behaviors.

## Customer workflow

1. **Connect and sign in.** Enter the team's Studio URL and Studio account.
   Both a website URL and an explicit `/api` URL are supported, as is a direct
   API URL. The URL must match the origin enabled in the plugin bundle.
2. **Choose a project and outputs.** Filter saved outputs by title or type;
   checked outputs are the only ones imported. Status and source version remain
   visible. Draft, reviewed and approved text are not interchangeable.
3. **Import selected copy.** Add styled title/body stories on new pages in the
   active document, or create a document when none is open. Long body stories
   thread through continuation pages. Existing page content is kept.
4. **Update selected imports.** Fetch current Studio versions and update linked
   stories only when their text still matches the last imported copy. Local
   edits, newer imported versions and native tables are skipped with a report.
5. **Use document tools.** Create a separate project deck, apply brand styles to
   linked copy, and check overset/empty frames, local edits and missing fonts.
6. **Preview copy-back.** Review the title and linked text before creating a new
   `client_review` draft in Studio. Other projects, other Studio origins and
   unlinked customer text are excluded. Threaded stories are read once.

Copy-back preserves original outputs, approvals and workflow status. A retry
uses the same request ID and returns the same draft, including after the API
restarts. If a request ID is reused for different copy, the API rejects it.
Viewers may read/import content; only project editors may copy it back.

## Connection and credentials

The panel uses the existing login endpoint's bearer token with cookies omitted.
Passwords are cleared after sign-in and never persisted. Tokens stay in memory
unless the user chooses **Remember this session securely**, which uses UXP's
encrypted `secureStorage`. Sign-out removes that saved session. Expired sessions
return to sign-in. Local storage holds only the last Studio URL.

Remote connections require HTTPS. HTTP is allowed only for loopback development.
Network requests have a deadline and do not follow redirects. The packaged
manifest and client both allow only the configured Studio origin; arbitrary
customer URLs do not require granting access to every Internet domain.

## Prepare a customer/test bundle

From the repository root:

```sh
python3 scripts/package_indesign_plugin.py \
  --server-url https://studio.example.com \
  --plugin-id YOUR_ADOBE_ISSUED_PLUGIN_ID \
  --output dist/brandstack-indesign-customer.zip
```

Replace the URL with an API/website reachable from the customer's machine.
The command writes matching manifest permissions and connection configuration,
includes runtime files/icons, excludes tests and secrets, and refuses to
overwrite an existing archive. `localhost` on a customer's machine points to
that customer's own computer.

For a local development bundle, omit the options:

```sh
python3 scripts/package_indesign_plugin.py
```

This produces `dist/brandstack-indesign-development.zip` for the local API on
port 9876. It is a UXP source bundle, not a `.ccx` installer.

## Load and distribute

On a licensed customer/test machine:

1. Extract the ZIP and enable developer mode in InDesign and Adobe's UXP
   Developer Tool (UDT).
2. Add the extracted `manifest.json` in UDT, select InDesign and load the plugin.
3. Open the BrandStack Studio panel from InDesign's plugin UI.
4. Run the acceptance checks below.
5. Before broad distribution, obtain the Adobe-issued plugin ID and package a
   `.ccx` using UDT. Customers install that package through Creative Cloud.

See Adobe's [plugin requirements](https://developer.adobe.com/indesign/uxp/plugins/getting-started/),
[packaging guide](https://developer.adobe.com/indesign/uxp/introduction/next-steps/distribution/packaging/)
and [distribution options](https://developer.adobe.com/indesign/uxp/introduction/next-steps/distribution/distribution-options/).

## Native acceptance

- Connect to the team's reachable URL; verify manifest permissions, TLS and any
  CORS requirements for the actual UXP origin. Configure an explicit origin if
  needed; do not enable arbitrary credentialed browser origins.
- Sign in, restart with/without remembering the session, expire the token and
  sign out. Confirm the password does not remain in the field.
- With two documents open, import bilingual output into the active one. Confirm
  other content stays intact, page geometry and measurement settings are kept,
  and body text continues without overset or missing CJK glyphs.
- Update unmodified imports after a Studio edit. Then edit the local text and
  confirm another update keeps that local edit and reports the conflict.
- Check brand font/color fallback and that InDesign Undo restores each edit.
- Preview copy-back; verify only the selected project's linked stories appear,
  including edited titles and threaded text. Create a draft and retry after a
  dropped response; there must be one draft and no changed approvals.
- Confirm a view-only account cannot create drafts, including after its role
  changes while the panel is open.

## Verification

```sh
node --test packages/indesign-plugin/tests/*.test.js
cd apps/api
.venv/bin/python -m pytest tests/test_indesign_panel.py tests/test_indesign_package.py -q
cd ../web
pnpm exec playwright test e2e/indesign-panel.spec.ts
```

The HTTP test runs the actual JavaScript client against the actual API using a
disposable account and bilingual content. It does not call a paid model.

## Boundaries

- Copy import converts Markdown headings/emphasis into editable plain text.
  Markdown tables retain their source text; this version does not create native
  InDesign tables or reconstruct arbitrary rich layout.
- Updates protect text edits; they do not merge simultaneous designer and
  Studio changes or automatically synchronize full layouts.
- Copy-back sends the preview snapshot into a new draft. Document edits made
  after preview require another preview to be included.
- Styling uses named BrandStack paragraph styles. Applying brand styles is an
  explicit action; visually review complex customer templates before delivery.
- Native layout QA reports overset and font availability; it cannot judge
  bilingual translation quality or guarantee correct glyph shaping.
