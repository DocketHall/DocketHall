# 5. What comes from a library

Date: 2026-12-31. Status: accepted.

## Decision

Code that is the same in every web application comes from a library. Code that says how a city works is our own.

| Job | Library | Where it is wrapped |
| --- | --- | --- |
| Loading, caching and refreshing what a page shows | TanStack Query | `web/src/core/loaded.ts`, `useApi.ts` |
| Addresses, Back and leaving a page | React Router | `web/src/core/address.ts`, `LeaveGuard.tsx` |
| Forms | React Hook Form | `web/src/core/form.ts`, `Form.tsx` |
| Dialogs, pop-ups, menus, autocomplete | React Aria | `web/src/core/DialogShell.tsx`, `Popover.tsx`, `ActionMenu.tsx` |
| TypeScript types of the API | `@hey-api/openapi-ts` | `web/src/core/apiTypes/`, made from `web/openapi.json` |

Screens use the wrapper, not the library. The wrapper holds what every screen should do alike, and a change of library
stays in one file.

Our own on purpose:

- **Money and dates.** Rounding, late fees and deadlines are the city's rules.
- **SQL and migrations.** See [1](0001-plain-sql.md) and [3](0003-schema-per-city.md).

## Before adding one

- It is kept up, and its licence can be used with the AGPL.
- Its size counts. `web/build-tools/downloadLimits.js` fails the build when a page starts with too much.
- What it replaces is deleted in the same pull request.
