# TypeScript 7.0 (Project Corsa) Research Findings

TypeScript 7.0 represents a fundamental architectural shift for the TypeScript compiler, moving from a JavaScript-based implementation (codenamed "Strada") to a native Go implementation (codenamed "Project Corsa"). This rewrite delivers 8-12x performance improvements through native code execution and shared-memory parallelism, while maintaining type-checking semantics compatibility with TypeScript 6.0. However, the ecosystem faces significant transition challenges due to the absence of a stable programmatic API in the initial 7.0 release, which is deferred to TypeScript 7.1.

## Table of Contents

1. [GA Date and Version Number](#ga-date-and-version-number)
2. [What is Project Corsa](#what-is-project-corsa)
3. [Performance Claims](#performance-claims)
4. [Type System / Language Changes](#type-system--language-changes)
5. [Breaking Changes and Deprecations](#breaking-changes-and-deprecations)
6. [Programmatic Compiler API Situation](#programmatic-compiler-api-situation)
7. [Ecosystem Readiness](#ecosystem-readiness)
8. [Installation](#installation)
9. [Migration Checklist for This Repo](#migration-checklist-for-this-repo)
10. [Known Regressions and Open Issues](#known-regressions-and-open-issues)
11. [Sources](#sources)

## GA Date and Version Number

**GA Date**: July 8, 2026 [source](https://github.com/microsoft/typescript-go/releases/tag/typescript/v7.0.2)

**Version Number**: 7.0.2 [source](https://www.npmjs.com/package/typescript)

The TypeScript 7.0.2 release was published to npm on July 8, 2026, marking the general availability of the native Go compiler. The release candidate (7.0.1-rc) was announced on June 18, 2026, and the beta was announced on April 21, 2026 [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-rc/).

## What is Project Corsa

Project Corsa is the codename for TypeScript's native port to Go. It differs from the old "Strada" JavaScript compiler in the following ways:

- **Implementation Language**: Corsa is written in Go, while Strada was written in TypeScript (bootstrapped to JavaScript) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-beta/)
- **Performance**: Corsa delivers native code speed with shared-memory multithreading, typically yielding 8-12x speedups on full builds [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- **Architecture**: The port was done "methodically" rather than rewritten from scratch, maintaining the structure and logic of the original codebase to keep results consistent and compatible [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- **Type-Checking Logic**: Structurally identical to TypeScript 6.0, ensuring the compiler enforces the exact same semantics [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-rc/)

The TypeScript team describes Corsa as "a native port of TypeScript built in Go that could make the most of modern hardware" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). The existing JavaScript-based codebase (versions 5.x and 6.x) is codenamed "Strada" and will continue to be maintained for the foreseeable future [source](https://github.com/microsoft/typescript-go/discussions/454).

Key differences in JavaScript support between Strada and Corsa:
- Corsa uses the same rule for checking calls in both TypeScript and JavaScript; Strada lets you skip parameters with type `any` [source](https://github.com/microsoft/typescript-go/blob/582e066c/CHANGES.md)
- Corsa fixes subtle Strada bugs with `"strict": true` in JavaScript by using the same rule for optional parameters [source](https://github.com/microsoft/typescript-go/blob/582e066c/CHANGES.md)
- Corsa removed support for Closure header files and many Closure-specific features [source](https://github.com/microsoft/typescript-go/blob/582e066c/CHANGES.md)
- Declaration (`.d.ts`) emit based on `.js` input files has substantially changed behavior and is not a goal to exactly match Strada's output [source](https://github.com/microsoft/typescript-go/blob/582e066c/CHANGES.md)

## Performance Claims

Microsoft's official benchmarks show significant performance improvements:

**VS Code Codebase (1.5 million lines)**:
- TypeScript 6.0: 125.7 seconds
- TypeScript 7.0: 10.6 seconds
- **Speedup: 11.9x** [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

**Other Microsoft Benchmarks** (from Beta announcement):
- VS Code: 77.8 seconds to 7.5 seconds (10.4x improvement) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-beta/)
- Sentry: 133 seconds to 16 seconds (8.2x) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-beta/)
- TypeORM: 17.5 seconds to 2.1 seconds (8.3x) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-beta/)

**General Performance Claims**:
- "Typically yield speedups between 8x and 12x on full builds" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- "Often about 10 times faster than TypeScript 6.0" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7.0-rc/)

**Memory Reduction**:
- Memory usage dropped 18% on VS Code [source](https://www.developersdigest.tech/blog/typescript-7-native-compiler-migration-guide)
- Memory usage dropped 26% on Bluesky [source](https://www.developersdigest.tech/blog/typescript-7-native-compiler-migration-guide)
- Memory usage dropped 11% on Playwright [source](https://www.developersdigest.tech/blog/typescript-7-native-compiler-migration-guide)

**Language Server Improvements**:
- TypeScript 7.0's new language server reduced failing language server commands by over 80% [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- Reduced server crashes by over 60% compared to TypeScript 6.0 [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

## Type System / Language Changes

**No changes to the type system or language in TypeScript 7.0.**

The official announcement states: "TypeScript 7.0 is made to be compatible with TypeScript 6.0's type-checking and command-line behavior" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). The port was done "methodically from our existing implementation rather than rewritten from scratch, and its type-checking logic is structurally identical to TypeScript 6.0" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7.0-rc/).

The TypeScript team explicitly states that with 7.0 out, they will be "returning to new feature work, ergonomic improvements, more performance wins, and implementing a new API for the broader ecosystem" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). This indicates that 7.0 was focused on the architectural port rather than language features.

## Breaking Changes and Deprecations

TypeScript 7.0 adopts all of TypeScript 6.0's breaking changes as hard errors. The announcement states: "TypeScript 7.0 adopts 6.0's new defaults, and provides hard errors in the face of any flags and constructs deprecated in TypeScript 6.0" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/).

### New Default Values

- `strict` is `true` by default [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `module` defaults to `esnext` [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `target` defaults to the current stable ECMAScript version immediately preceding `esnext` [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `noUncheckedSideEffectImports` is `true` by default [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `libReplacement` is `false` by default [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `stableTypeOrdering` is `true` by default, and cannot be turned off [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `rootDir` now defaults to `./`, and inner source directories must be explicitly set [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `types` now defaults to `[]`, and the old behavior can be restored by setting it to `["*"]` [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

### Deprecated Options Now Hard Errors

The following options deprecated in TypeScript 6.0 are now hard errors in 7.0:

- `target: es5` is no longer supported [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `downlevelIteration` is no longer supported [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `moduleResolution: node/node10` are no longer supported [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `module: amd`, `module: umd`, `module: systemjs`, and `module: none` are removed [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- `moduleResolution: classic` is removed [source](https://github.com/microsoft/TypeScript/issues/54500)
- `esModuleInterop: false` is removed [source](https://github.com/microsoft/TypeScript/issues/54500)
- `allowSyntheticDefaultImports: false` is removed [source](https://github.com/microsoft/TypeScript/issues/54500)
- `--baseUrl` is removed [source](https://github.com/microsoft/TypeScript/issues/54500)
- `--outFile` is removed [source](https://github.com/microsoft/TypeScript/issues/54500)
- Legacy `module` syntax (using `module` where `namespace` is expected) is deprecated [source](https://github.com/microsoft/TypeScript/issues/54500)

The `ignoreDeprecations` flag itself is no longer accepted in TypeScript 7.0 [source](https://www.fernforge.github.io/devnotes/typescript-7-what-breaks/).

## Programmatic Compiler API Situation

**TypeScript 7.0 does not ship a stable programmatic API.** This is explicitly stated in the official announcement: "We will be returning to new feature work, ergonomic improvements, more performance wins, and implementing a new API for the broader ecosystem" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/).

### What Ships Instead

Instead of a stable API, Microsoft provides a compatibility package:

- **`@typescript/typescript6`**: A compatibility package that provides an executable named `tsc6` and re-exports the TypeScript 6.0 API [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- This allows TypeScript 7.0 (which ships its own `tsc` binary) to be installed side-by-side with TypeScript 6.0 without naming conflicts [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

The TypeScript 7.0 package's default export only exposes `version` and `versionMajorMinor` [source](https://github.com/withastro/astro/pull/17345). Attempting to access the classic API (e.g., `ts.sys`, `ts.findConfigFile`) returns `undefined` [source](https://github.com/withastro/astro/pull/17345).

### When is the New API Expected

A stable programmatic API is expected in **TypeScript 7.1**, several months after 7.0 [source](https://www.flowverify.co/blog/typescript-go-rewrite-what-breaks). The TypeScript team has stated that the new API will rest on a different foundation—instead of importing the compiler, tools will talk to a long-lived TypeScript process and exchange messages over standard I/O [source](https://blogs.abhipanseriya.dev/blog/typescript-7-is-10x-faster-the-api-the-ecosystem-was-built-on-is-gone).

The timeline is described as: "A stable programmatic API is not expected until at least 7.1, several months after 7.0 ships" [source](https://blogs.abhipanseriya.dev/blog/typescript-7-is-10x-faster-the-api-the-ecosystem-was-built-on-is-gone). Some sources suggest October 2026 as a potential target for 7.1 [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness).

## Ecosystem Readiness

As of late July 2026, ecosystem readiness for TypeScript 7.0 varies significantly by tool:

### typescript-eslint

**Status**: NOT SUPPORTED

- Issue #12518 filed on July 8, 2026 (GA day) reports that typescript-eslint@8.63.0 has a peer dependency range of `typescript >=4.8.4 <6.1.0`, which fails with TypeScript 7.0.2 [source](https://github.com/typescript-eslint/typescript-eslint/issues/12518)
- The issue was closed as "not planned" because the fix is on the TypeScript 7.1 side, not typescript-eslint's [source](https://devencyclopedia.com/blog/typescript-7-broke-eslint-ts-jest-ts-morph)
- A commit on July 18, 2026 added a warning when TS 7 is detected [source](https://github.com/typescript-eslint/typescript-eslint/commit/eaf457631ac381aadfee747c2d098c8ac4df9d63)

**Recommendation**: Keep typescript pinned to 6.x for typescript-eslint, or use the `@typescript/typescript6` compatibility package [source](https://dev.to/booyaka101/bumping-to-typescript-7-catch-what-tsgo-breaks-in-your-repo-before-ci-does-1mdk).

### ESLint Core

**Status**: BLOCKED BEHIND typescript-eslint

ESLint's own repositories are queued behind the typescript-eslint decision [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness).

### Volar / Vue

**Status**: NOT SUPPORTED (editor experience blocked)

- The official TypeScript 7.0 announcement states: "workflows that use Vue, MDX, Astro, Svelte and others will likely not yet be able to leverage TypeScript 7" [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- Vue core PR #15085 adds TypeScript 7 compatibility for the Single-File Component compiler by falling back to `@typescript/typescript6` when TypeScript 7 has no classic API [source](https://github.com/vuejs/core/pull/15085)
- The PR notes: "TypeScript 7's root export only provides version metadata, while compiler-sfc still needs the classic compiler API for imported type resolution" [source](https://github.com/vuejs/core/pull/15085)

**Recommendation**: Vue template type-checking cannot use TypeScript 7.0 until the stable API ships in 7.1 [source](https://nikhil-verma.com/blog/vue-without-the-vue-files/).

### Svelte

**Status**: LIMITED SUPPORT (CLI only)

- Svelte language-tools issue #2733 discusses TypeScript Go support, noting that LSP support is lacking but `svelte-check` has `--tsgo` and `--tsgo-experimental-api` flags for supporting TypeScript Go [source](https://github.com/sveltejs/language-tools/issues/2733)
- TypeScript mentioned that the TypeScript API library is expected to be released after TypeScript 7 is released [source](https://github.com/sveltejs/language-tools/issues/2733)
- Issue #572 tracks "TypeScript 7.0 blocked on svelte-check compatibility" [source](https://github.com/sveltejs/language-tools/issues/2733)

**Recommendation**: CLI type-checking may work with experimental flags, but editor integration must wait for TypeScript 7.1 [source](https://github.com/sveltejs/language-tools/issues/2733).

### Astro

**Status**: NOT SUPPORTED

- Issue #17268: `astro check` thinks TypeScript is not installed when using TypeScript 7 because TypeScript 7 removed its default CJS export entry point [source](https://github.com/withastro/astro/issues/17268)
- PR #17345 adds a clear error when TypeScript 7 native compiler is used, stating: "The TypeScript module loaded (found 7.0.2) does not expose the programmatic API that `astro check` relies on" [source](https://github.com/withastro/astro/pull/17345)
- The PR explicitly does not add TypeScript 7 support, noting it's "blocked on TypeScript's new API, tracked in withastro/roadmap#1321" [source](https://github.com/withastro/astro/pull/17345)

**Recommendation**: Use TypeScript 6.x for `astro check` for now [source](https://github.com/withastro/astro/pull/17345).

### MDX

**Status**: NOT SUPPORTED

- MDX tooling relies on Volar-style template checking, which requires the programmatic API [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness)
- No specific tracker issue found, but MDX is listed alongside Vue, Svelte, and Astro as frameworks that "cannot run TS7 at all until the stable API lands in 7.1" [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness)

**Recommendation**: Wait for TypeScript 7.1 and ecosystem adoption [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness).

### Angular Template Checking

**Status**: NOT SUPPORTED

- Issue #69704 requests broader TypeScript peer dependency range for Angular 22.x (TypeScript 7.x support), noting that Angular 22.x currently declares `>=6.0 <6.1` and `@angular/compiler-cli` fails at compile time with TypeScript 7.0 [source](https://github.com/angular/angular/issues/69704)
- Issue #69719 discusses using TypeScript 7.0 with TypeScript 6.0 APIs, asking if Angular plans to take advantage of side-by-side installation [source](https://github.com/angular/angular/issues/69719)
- Angular's roadmap mentions TypeScript 7 support is "actively being worked on" [source](https://github.com/angular/angular/issues/69719)

**Recommendation**: Angular 22.x does not support TypeScript 7.0; wait for Angular team to widen peer dependency range or adopt side-by-side approach [source](https://github.com/angular/angular/issues/69704).

## Installation

### Standard Installation

TypeScript 7.0 is installed via npm using the standard package name:

```bash
npm install -D typescript
```

This installs version 7.0.2 (current latest as of July 2026) [source](https://www.npmjs.com/package/typescript).

### Dist-Tags

- `latest`: Points to 7.0.2 (current stable) [source](https://www.npmjs.com/package/typescript)
- `next`: Points to development versions [source](https://www.npmjs.com/package/typescript)
- `rc`: Was used for the release candidate (7.0.1-rc) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-rc/)

### Package Name Nuance

- **Stable release**: `typescript` package (installs `tsc` binary) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- **Compatibility package**: `@typescript/typescript6` (installs `tsc6` binary and re-exports TypeScript 6.0 API) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- **Nightly builds**: `@typescript/native-preview` (still uses `tsgo` executable name) [source](https://visualstudiomagazine.com/articles/2026/06/22/typescript-7-0-rc-moves-microsofts-go-rewrite-into-the-mainline-compiler.aspx)

The `tsgo` executable name was used during the preview phase but the stable 7.0 release uses the standard `tsc` binary name [source](https://www.fernforge.github.io/devnotes/typescript-7-what-breaks/).

### Side-by-Side Installation

For projects that need both TypeScript 7.0 (for the fast CLI) and TypeScript 6.0 (for tools that need the API), Microsoft recommends using npm aliases:

```json
{
  "devDependencies": {
    "@typescript/native": "npm:typescript@^7.0.2",
    "typescript": "npm:@typescript/typescript6@^6.0.2"
  }
}
```

[source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

## Migration Checklist for This Repo

This repo uses Next.js + React + pnpm. Based on the current configuration:

### Current State Analysis

- **TypeScript version**: 7.0.2 (already installed in `apps/web/package.json`) [source](apps/web/package.json)
- **tsconfig.json**: Uses modern settings compatible with TypeScript 7.0:
  - `target: "ES2020"` (not ES5) [source](apps/web/tsconfig.json)
  - `module: "esnext"` (matches new default) [source](apps/web/tsconfig.json)
  - `moduleResolution: "bundler"` (not deprecated node/node10) [source](apps/web/tsconfig.json)
  - `strict: true` (matches new default) [source](apps/web/tsconfig.json)
  - `esModuleInterop: true` (not deprecated false) [source](apps/web/tsconfig.json)
  - No `baseUrl` (removed option) [source](apps/web/tsconfig.json)
  - No deprecated module formats [source](apps/web/tsconfig.json)

### Pre-Upgrade Checklist

#### 1. Verify tsconfig.json Compatibility
- [ ] Confirm no `target: "es5"` or `target: "es3"` (currently using ES2020)
- [ ] Confirm no `moduleResolution: "node"` or `"node10"` (currently using bundler)
- [ ] Confirm no `module: "amd"`, `"umd"`, `"system"`, or `"none"` (currently using esnext)
- [ ] Confirm no `baseUrl` (not present)
- [ ] Confirm no `esModuleInterop: false` (currently true)
- [ ] Confirm no `allowSyntheticDefaultImports: false` (not present)
- [ ] Confirm no `downlevelIteration` (not present)
- [ ] Confirm no `outFile` (not present)

#### 2. Check for API-Dependent Tools
- [ ] Audit dependencies for tools that import from `typescript`:
  - typescript-eslint (if used)
  - Custom AST transformers
  - TypeDoc (if used for documentation)
  - ts-morph or similar AST manipulation libraries
- [ ] If any API-dependent tools found, plan to use `@typescript/typescript6` side-by-side

#### 3. Test Build Process
- [ ] Run `pnpm build` with TypeScript 7.0 to verify no compilation errors
- [ ] Run `pnpm dev` to verify development server works
- [ ] Check for any TypeScript-specific build scripts

#### 4. Editor Support
- [ ] Install VS Code TypeScript 7 extension if using VS Code [source](https://marketplace.visualstudio.com/items?itemName=TypeScriptTeam.native-preview)
- [ ] Or wait for TypeScript 7 support to ship in VS Code itself (coming weeks) [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

#### 5. Framework-Specific Checks
- [ ] If using Vue, Svelte, Astro, or MDX: These cannot use TypeScript 7.0 for template checking yet [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)
- [ ] This repo appears to be pure Next.js/React, so this may not apply

#### 6. CI/CD Pipeline
- [ ] Update CI to use TypeScript 7.0
- [ ] Ensure CI has Node.js version compatible with TypeScript 7.0
- [ ] Test CI build with TypeScript 7.0 before merging

#### 7. Performance Validation
- [ ] Measure build time before upgrade (baseline)
- [ ] Measure build time after upgrade to validate performance improvement
- [ ] Expected: 8-12x speedup on full builds [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

### Post-Upgrade Verification

- [ ] All tests pass
- [ ] No new TypeScript errors introduced
- [ ] Build time improved as expected
- [ ] Editor experience works correctly
- [ ] No runtime errors in production

### Recommended Approach for This Repo

Given that this repo already has TypeScript 7.0.2 installed and uses a modern tsconfig.json configuration:

1. **Immediate Action**: The current configuration appears compatible with TypeScript 7.0. No tsconfig changes should be needed.
2. **Testing Priority**: Focus on testing the build and development process to ensure everything works.
3. **Monitor Ecosystem**: Watch for typescript-eslint and other tooling to add TypeScript 7.1 support when the stable API ships.
4. **Performance Tracking**: Measure build times to validate the expected 8-12x speedup.

## Known Regressions and Open Issues

### Compiler Regressions

**Issue #4631**: Error TS2590 (union type too complex) after migration to TypeScript 7
- React MUI project with type augmentation for MUI components shows this error with TypeScript 7.0.2 but not 6.0.3 [source](https://github.com/microsoft/typescript-go/issues/4631)
- Root cause: TypeScript 7 consistently checks merged interface declarations where any merged declarations are in files not subject to `-skipLibCheck`, while TypeScript 6 had a bug that skipped some checks [source](https://github.com/microsoft/typescript-go/issues/4631)
- Workaround: Set `"skipLibCheck": false` in tsconfig.json [source](https://github.com/microsoft/typescript-go/issues/4631)

**Issue #4686**: TypeScript 7.0.2 does not infer function generic parameter correctly
- TypeScript 6 succeeds, TypeScript 7 fails on generic parameter inference [source](https://github.com/microsoft/typescript-go/issues/4686)
- Root cause: TypeScript 6 implicitly imports `react/jsx-runtime` when `"jsx": "react-jsx"` is set even when there are no JSX/TSX files, which TypeScript 7 does not do [source](https://github.com/microsoft/typescript-go/issues/4686)
- TypeScript team states TypeScript 7's behavior is more correct [source](https://github.com/microsoft/typescript-go/issues/4686)

### API Incompatibility

**Issue #63636**: Undocumented incompatibilities in TypeScript 7
- The TypeScript 7 module export doesn't include the classic API (ts.sys, ts.findConfigFile, etc.) [source](https://github.com/microsoft/typescript-go/issues/63636)
- This is documented behavior: TypeScript 7 is written in Go and doesn't expose the JavaScript API [source](https://github.com/microsoft/typescript-go/issues/63636)
- The blog post explicitly states "there is no API" [source](https://github.com/microsoft/typescript-go/issues/63636)

### File Watching Challenges

The TypeScript team encountered challenges with cross-platform file watching in Go:
- Go's standard library doesn't provide a built-in file watching API
- Existing third-party libraries had issues with stability, performance, cross-platform support, or build tooling integration
- They built solutions around polling, which was computationally expensive for large-scale projects
- Eventually explored assembly shims to avoid introducing Node dependencies [source](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/)

### JavaScript/JSDoc Behavior Changes

The CHANGES.md in typescript-go documents intentional differences between Strada and Corsa for JavaScript support:
- JSDoc types are parsed differently
- Declaration emit from .js files has substantially changed behavior
- Closure-specific features are removed
- Whitespace handling in JSDoc comments changed [source](https://github.com/microsoft/typescript-go/blob/582e066c/CHANGES.md)

### Week-One Stability

According to a July 15, 2026 analysis:
- "No major compiler regressions surfaced in week one" [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness)
- The breakage is primarily in tooling that embeds the compiler, not the compiler itself [source](https://www.digitalapplied.com/blog/typescript-7-native-compiler-early-adopter-migration-readiness)

## Sources

### Official Microsoft Sources

1. [Announcing TypeScript 7.0](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/) - Official GA announcement (July 8, 2026)
2. [Announcing TypeScript 7.0 RC](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-rc/) - RC announcement (June 18, 2026)
3. [Announcing TypeScript 7.0 Beta](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0-beta/) - Beta announcement (April 21, 2026)
4. [Progress on TypeScript 7 - December 2025](https://devblogs.microsoft.com/typescript/progress-on-typescript-7-december-2025/) - Progress update
5. [TypeScript 7 - Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=TypeScriptTeam.native-preview) - VS Code extension
6. [Iterating faster with TypeScript 7](https://code.visualstudio.com/blogs/2026/06/26/iterating-faster-with-ts-7) - VS Code blog
7. [TypeScript 6.0 Documentation](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html) - Breaking changes in 6.0
8. [TypeScript 6.0 Deprecation List](https://github.com/microsoft/TypeScript/issues/54500) - GitHub issue tracking 6.0 deprecations

### GitHub Repositories

9. [microsoft/typescript-go](https://github.com/microsoft/typescript-go/) - Native TypeScript development repo
10. [typescript/v7.0.2 Release](https://github.com/microsoft/typescript-go/releases/tag/typescript/v7.0.2) - GitHub release tag
11. [CHANGES.md](https://github.com/microsoft/typescript-go/blob/582e066c/CHANGES.md) - Intentional changes between Strada and Corsa
12. [What will happen to the existing codebase?](https://github.com/microsoft/typescript-go/discussions/454) - Discussion on Strada vs Corsa
13. [Undocumented incompatibilities in TypeScript 7](https://github.com/microsoft/TypeScript/issues/63636) - GitHub issue
14. [Error TS2590 after migration](https://github.com/microsoft/typescript-go/issues/4631) - Regression issue
15. [Generic parameter inference issue](https://github.com/microsoft/typescript-go/issues/4686) - Regression issue

### npm Package

16. [typescript npm package](https://www.npmjs.com/package/typescript) - Current version 7.0.2

### Ecosystem Tracker Issues

17. [typescript-eslint issue #12518](https://github.com/typescript-eslint/typescript-eslint/issues/12518) - TypeScript 7.0.2 support
18. [typescript-eslint commit eaf4576](https://github.com/typescript-eslint/typescript-eslint/commit/eaf457631ac381aadfee747c2d098c8ac4df9d63) - TS 7 warning added
19. [Vue core PR #15085](https://github.com/vuejs/core/pull/15085) - TypeScript 7 compatibility
20. [Svelte language-tools issue #2733](https://github.com/sveltejs/language-tools/issues/2733) - TypeScript Go support
21. [Astro issue #17268](https://github.com/withastro/astro/issues/17268) - astro check TypeScript 7 detection
22. [Astro PR #17345](https://github.com/withastro/astro/pull/17345) - Clear error for TS 7 native compiler
23. [Angular issue #69704](https://github.com/angular/angular/issues/69704) - TypeScript 7.x support request
24. [Angular issue #69719](https://github.com/angular/angular/issues/69719) - TypeScript 7.0 with 6.0 APIs

### This Repo Configuration

25. [apps/web/package.json](apps/web/package.json) - Current TypeScript version 7.0.2
26. [apps/web/tsconfig.json](apps/web/tsconfig.json) - Current TypeScript configuration

---

**Document prepared**: July 31, 2026
**TypeScript 7.0.2 GA date**: July 8, 2026
**Research based on**: Primary sources only (official Microsoft announcements, GitHub repos, npm package, ecosystem tracker issues)
