# TypeScript in the web app

Everything in `web/src` is TypeScript (`.ts` and `.tsx`) except the tests. `tests/rules/test_frontend.py` fails on any other `.js`, `.jsx`, `.mjs` or `.cjs` file there.

## What is checked

`npm run typecheck` checks every `.ts` and `.tsx` file in `web/src` with `strict` on, tests aside. `npm run lint` runs every rule, among them: no `any`, no `@ts-ignore` or `@ts-nocheck`, and `@ts-expect-error` needs a reason. Some rules use the types: a promise nobody waits for, and an `as` or `!` that changes nothing.

ESLint leaves `no-undef`, `no-redeclare` and similar rules to `tsc`, which reports the same mistakes, and uses the TypeScript version of `no-unused-vars`.

`tsc` is TypeScript 7. The package named `typescript` is TypeScript 6's API (`@typescript/typescript6`), which only the linter's parser reads, because `typescript-eslint` cannot use 7 yet. This is [the arrangement TypeScript recommends](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). Run `npm run typecheck`, not `tsc6`.

## Writing code

- **Import lines name `.js` or `.jsx`**, not `.ts` or `.tsx`: `./Thing.jsx` finds `Thing.tsx` in Vite, Vitest and `tsc`; so do `vi.mock` and the script tags in the HTML pages.
- **No `any`** and no `@ts-` comment unless there is no other way, with the reason on the same line. Use `unknown` for a value you have not checked. Avoid `as` and `!` where a type guard or a better type will do.
- A `// Comment` or JSDoc description is welcome. Do not repeat in JSDoc the types that TypeScript syntax states.
- Tests (`__tests__/`, `*.test.*` and `web/src/test/`) are in JavaScript and are not type-checked.
- Some tests read source files as text (`tests/rules/`, `web/src/test/rules/`) and may look for an exact line. If one fails, keep the line as it reads, or update the test to mean the same thing.

## Where types go

- Data from the API: `web/src/core/apiTypes/`, made from the API itself. See below.
- Another name for such a type, or one built from it, that several features read: `web/src/core/types.ts`.
- The same for one feature: `types.ts` in its folder, such as `modules/agendas/types.ts`.
- The props of a component, and types only one file uses: in that file.

A module cannot import types from another module, the same as code. Import types with `import type`:

```ts
import type { BillPayload } from '../../core/types.js';
```

## The API's types

Never write by hand what the server sends.

1. A route names its answer: `response_model=PermitDetailOut`. The models are in `answers.py` and `staff_answers.py` of each folder in `api/app/`, and the lists of values in `values.py`.
2. `python scripts/describe_api.py` writes `web/openapi.json` from the routes. Run it after a change to a route or a model, and commit the file. `tests/rules/test_api_description.py` fails when it is out of date.
3. `npm run types` makes `web/src/core/apiTypes/` from that file, with `@hey-api/openapi-ts`. `npm run lint` and `npm run typecheck` run it first. Git ignores the folder.

A request names the type, as in `api<PermitDetailOut>(...)`. The lint rule `api/answer` (`web/eslint-rules/apiAnswer.js`) fails when the address does not exist or the type is not the one it answers with, and `npx eslint src --fix` puts the right one there. A request that names none answers `unknown`.

A number that is text while somebody types it is `WhileTyped<PermitUseOut, 'sort_order'>` (`core/types.ts`).

## Checking your work

```bash
cd web && npm ci && npm run lint && npm run typecheck && npm test && npm run build
cd .. && pytest tests/rules && python3 scripts/security_guard.py
```
