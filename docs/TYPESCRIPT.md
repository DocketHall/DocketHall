# Converting the web app to TypeScript

`web/src` is moving from JavaScript to TypeScript a folder at a time. Both languages build and run together.

## What is checked

| | `.js`, `.jsx` | `.ts`, `.tsx` |
| --- | --- | --- |
| `npm run typecheck` | `checkJs`, not strict | `strict` |
| `npm run lint` | every rule | every rule, plus no `any`, no `@ts-ignore` or `@ts-nocheck`, and `@ts-expect-error` needs a reason |

Nothing lists the converted files: renaming one is enough.

In TypeScript files, ESLint leaves `no-undef`, `no-redeclare` and similar rules to `tsc`, which reports the same mistakes, and uses the TypeScript version of `no-unused-vars`.

`tsc` is TypeScript 7. The package named `typescript` is TypeScript 6's API (`@typescript/typescript6`), which only the linter's parser reads, because `typescript-eslint` cannot use 7 yet. This is [the arrangement TypeScript recommends](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). Run `npm run typecheck`, not `tsc6`.

## Converting a file

1. `git mv Thing.jsx Thing.tsx` (`.js` becomes `.ts`, or `.tsx` if it has JSX).
2. **Leave every import line that names it alone.** `./Thing.jsx` finds `Thing.tsx` in Vite, Vitest and `tsc`; so do `vi.mock` and the script tags in the HTML pages. Keep writing imports the same way in new code: `.js` or `.jsx`, not `.ts` or `.tsx`.
3. Add types until `npm run typecheck` and `npm run lint` pass.
4. If the file is named in `web/eslint-suppressions.json`, `tests/rules/lint_exceptions.json` or `tests/rules/long_files.txt`, change the file name there and nothing else. Never add an entry or raise a count or a length.
5. A file may be at most 600 lines (`tests/rules/test_file_sizes.py`), types included. If types would take a file past that, put them in the folder's `types.ts`.

Keep tests (`__tests__/`) in JavaScript for now: they are not type-checked, and they show that a conversion changed nothing.

## Rules

- **No change in behavior.** Types only. Do not add checks, defaults or `?.` to satisfy the compiler if they change what happens; if the compiler has found a real bug, note it in the pull request and fix it in its own.
- **No `any`** and no `@ts-` comment unless there is no other way, with the reason on the same line. Use `unknown` for a value you have not checked. Avoid `as` and `!` where a type guard or a better type will do.
- Do not split, rename or tidy code in the same pull request.
- A `// Comment` or JSDoc description stays. Remove the JSDoc types that TypeScript syntax replaces.

## Where types go

- Data from the API that several features read: `web/src/core/types.ts`.
- Data that one feature reads: `types.ts` in its folder, such as `modules/agendas/types.ts`.
- The props of a component, and types only one file uses: in that file.

A module cannot import types from another module, the same as code. Import types with `import type`:

```ts
import type { BillPayload } from '../../core/types.js';
```

Type the API's data by what the server sends: check the route in `api/app/`.

## Working beside other conversions

- Edit your own folder. To use a new shared type, put it in your folder's `types.ts` and say in the pull request that it could move to `core/types.ts`.
- JavaScript files import your components and functions, and are still checked against your types. A prop or argument a caller leaves out must be optional (`title?: string`). If `npm run typecheck` reports an error in a JavaScript file you do not own, loosen your type; do not edit the caller.
- A JavaScript component you use may look, to TypeScript, as if every prop were required. Prefer adding a JSDoc type to it if it is in your folder. If it is not, pass the props it needs, or describe it where you use it; do not convert another folder's file.
- Some tests read source files as text (`tests/rules/`, `web/src/test/rules/`). They find a file in either language, but may look for an exact line. If one fails, keep the line as it reads, or update the test to mean the same thing.

## Checking your work

```bash
cd web && npm ci && npm run lint && npm run typecheck && npm test && npm run build
cd .. && pytest tests/rules && python3 scripts/security_guard.py
```
