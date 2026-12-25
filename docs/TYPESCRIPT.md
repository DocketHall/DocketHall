# TypeScript in the web app

Everything in `web/src` is TypeScript (`.ts` and `.tsx`) except the tests. `tests/rules/test_frontend.py` fails on any other `.js`, `.jsx`, `.mjs` or `.cjs` file there.

## What is checked

`npm run typecheck` checks every `.ts` and `.tsx` file in `web/src` with `strict` on, tests aside. `npm run lint` runs every rule, among them: no `any`, no `@ts-ignore` or `@ts-nocheck`, and `@ts-expect-error` needs a reason.

ESLint leaves `no-undef`, `no-redeclare` and similar rules to `tsc`, which reports the same mistakes, and uses the TypeScript version of `no-unused-vars`.

`tsc` is TypeScript 7. The package named `typescript` is TypeScript 6's API (`@typescript/typescript6`), which only the linter's parser reads, because `typescript-eslint` cannot use 7 yet. This is [the arrangement TypeScript recommends](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). Run `npm run typecheck`, not `tsc6`.

## Writing code

- **Import lines name `.js` or `.jsx`**, not `.ts` or `.tsx`: `./Thing.jsx` finds `Thing.tsx` in Vite, Vitest and `tsc`; so do `vi.mock` and the script tags in the HTML pages.
- **No `any`** and no `@ts-` comment unless there is no other way, with the reason on the same line. Use `unknown` for a value you have not checked. Avoid `as` and `!` where a type guard or a better type will do.
- A file may be at most 600 lines (`tests/rules/test_file_sizes.py`), types included. If types would take a file past that, put them in the folder's `types.ts`.
- A `// Comment` or JSDoc description is welcome. Do not repeat in JSDoc the types that TypeScript syntax states.
- Tests (`__tests__/`, `*.test.*` and `web/src/test/`) are in JavaScript and are not type-checked.
- Some tests read source files as text (`tests/rules/`, `web/src/test/rules/`) and may look for an exact line. If one fails, keep the line as it reads, or update the test to mean the same thing.

## Where types go

- Data from the API that several features read: `web/src/core/types.ts`.
- Data that one feature reads: `types.ts` in its folder, such as `modules/agendas/types.ts`.
- The props of a component, and types only one file uses: in that file.

A module cannot import types from another module, the same as code. Import types with `import type`:

```ts
import type { BillPayload } from '../../core/types.js';
```

Type the API's data by what the server sends: check the route in `api/app/`.

## Checking your work

```bash
cd web && npm ci && npm run lint && npm run typecheck && npm test && npm run build
cd .. && pytest tests/rules && python3 scripts/security_guard.py
```
