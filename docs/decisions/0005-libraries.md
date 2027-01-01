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
| Checking Microsoft's sign-in tokens | PyJWT | `api/app/sign_in/sso_oidc.py` |
| Calling Stripe, and checking its webhooks | `stripe` | `api/app/payments/stripe_api.py` |
| Which package may import which | import-linter | `[tool.importlinter]` in `pyproject.toml` |
| TypeScript types of the API | `@hey-api/openapi-ts` | `web/src/core/apiTypes/`, made from `web/openapi.json` |
| Making small mistakes in the web app, to test its tests | Stryker | `web/scripts/plantBugs.mjs` |

Screens use the wrapper, not the library. The wrapper holds what every screen should do alike, and a change of library
stays in one file.

Our own on purpose:

- **Money and dates.** Rounding, late fees and deadlines are the city's rules.
- **SQL and migrations.** See [1](0001-plain-sql.md) and [3](0003-schema-per-city.md).

- **Background jobs** (`background.py`, `worker.py`, `messages/outbox.py`). [Procrastinate](https://procrastinate.readthedocs.io/en/main/howto/production/schema.html)
  is the closest fit: it runs on PostgreSQL alone. But an installation of it works in one database schema, and we have one for
  each city. We would run a worker for each city, or keep every city's emails in one shared table, outside the city's backup.
  Ours is small, and an email is saved in the same transaction as the change it is about. Look again if jobs ever need
  priorities, long chains, or many servers.
- **Planted bugs** (`scripts/plant_bugs.py`). The known tools ([mutmut](https://mutmut.readthedocs.io), Cosmic Ray) change Python
  code. Many of our rules on who sees what are in SQL text, which ours changes too. It also tries only the lines of a pull request,
  with the tests that run them, on a PostgreSQL database for each process.

## Before adding one

- It is kept up, and its licence can be used with the AGPL.
- Its size counts. `web/build-tools/downloadLimits.js` fails the build when a page starts with too much.
- What it replaces is deleted in the same pull request.
