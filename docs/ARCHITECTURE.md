# Architecture

How DocketHall is put together and where new code goes. Paths are from the repository root.

## Names

The product is DocketHall, and `dockethall` is its name in settings: environment variables such as `DOCKETHALL_PORT`, folders such as `/etc/dockethall` and `/opt/dockethall`, the Docker stack and image names, and the default database name and user. Installed cities depend on these. Do not rename one without a plan that keeps existing installs working.

## Parts

| Part | Where | What it is |
| --- | --- | --- |
| Web | `web/` | React and Vite, served by nginx, which also forwards `/api/` to the API |
| API | `api/app/` | FastAPI, run as one `uvicorn` process |
| Worker | `api/app/worker.py` | Optional second process from the API's image, for [background work](#background-work) |
| Database | PostgreSQL | Reached with `psycopg`; there is no ORM |
| Files | `api/app/storage/` | S3-compatible storage (SeaweedFS in the stack file) or a local folder |

`docker-stack.yml` describes a production install. `docker-compose.demo.yml` describes the public demo.

## A request

nginx serves two HTML entry points: `web/index.html` (public site, `home.tsx`, including the City Code reader) and `web/app.html` (signed-in workspace, `main.tsx`, `core/CoreShell.tsx` and the screens in `admin/`). It asks the API whether there is a session before it serves the workspace.

An API request then passes, in this order (`api/app/main.py`):

1. **Tenant:** the city is chosen and stays current for the rest of the request. `/api/health` and `/api/platform/` skip this.
2. **Rate limit, logging and security headers.**
3. **Origin check** for requests that change something.
4. **Demo guard**, which refuses infrastructure changes in demo mode.
5. **Body limits** (`middleware/body_guard.py`): 1 MiB, more for a file upload by someone signed in. A module says which of its screens save more text (`long_texts`).
6. **Feature switches** (`registry/feature_gate.py`), then, for a module's routes, a check that the module is on.
7. **The route**, which states who may call it, usually with `Depends(require_permission(...))`.
8. **The answer**, which has the fields of the route's `response_model` (`answers/`). A page for the public sends only the fields that its `PublicAnswer` names. For somebody signed in, an `Answer` that does not fit its model is still sent, and logged; in the tests it fails. `web/openapi.json` describes all of them, and the web app's types are made from it ([how](TYPESCRIPT.md#the-apis-types)).

## Tenancy

Each city has its own PostgreSQL schema. The default city uses `public`; others use `tenant_<slug>` and are listed in `public.platform_tenants`. With `MULTI_TENANT` off there is only the default city. With it on, the city comes from the host name (a custom domain, or a subdomain of `TENANT_BASE_DOMAIN`).

- `tenancy.tenant_context(slug, schema)` sets the current city.
- `db.pool.connection()` gives a connection that finds that schema's tables, so queries do not name it. On a server with several cities it refuses work that has no current city.
- A request holds one database connection at a time. Pass `conn` on, or use `db.pool.reading()` for a short read that may run inside someone else's `with`. Requests that hold one and wait for another stop each other when many come at once. The tests fail on it.
- `db.raw_connection()` finds the tables in `public`. Use it only for data shared by all cities. Those tables are in `schema_changes/server_tables.py`, with migrations of their own.
- What many functions look up for one page, such as which modules are on, is read once in a request (`db/request_memory.py`). Whoever changes it calls `forget`.
- `storage.get_storage_client()` prefixes file keys with `tenants/<slug>/` for every city but the default. Always use it for files.
- Work that runs outside a request, including background threads, must enter a tenant context itself.
- A city whose upgrade fails at the start is closed: its pages answer 503 and its jobs do not run, while the other cities open. The next start tries again.

## Audit log

`record_audit(..., conn=conn)` writes the entry in the transaction of the change, so neither is saved without the other. Put it in the function that makes the change, not in the route that calls it. `record_event` is only for what changes nothing in the database, such as a download or an email that has gone out.

## Modules

A module is a feature a city can turn off. Each is a `CivicModule` (`registry/`), which lists what the feature adds to the shared parts of the app: its routers, tables, permissions, feature switches, menu entries and backup tables, and six groups for the rest: `public` (the city's website), `account` (My Account), `alerts` (who is told what), `billing`, `files` (what is in storage) and `jobs` (background work). The types are in `registry/module_parts.py`, and for payments in `registry/payable.py`. Leave out what the module does not have:

```python
MODULE = CivicModule(
    id="gallery",
    name="Photo Gallery",
    description="Organize municipal photos into albums.",
    routers=[routes.router],
    tables=schema.TABLES,
    backup_tables=BACKUP_TABLES,
    permissions=[{"key": "gallery.manage", "label": "Manage Photo Albums"}],
    public=PublicSite(cards=(PublicCard("gallery", "/gallery"),)),
    files=Files(stored=(StoredFiles("photo_items", "object_key", "Photo gallery: {label}"),)),
)
```

mypy finds a misspelt field or key. The server does not start when a module contradicts itself or another (`registry/module_checks.py`): a menu item for a switch that does not exist, a stored file that no backup has, or two modules with the same permission. A module's assistant tool may not have the name of a shared one either (`ai_assistant/catalog.py`).

`modules/__init__.py` finds them by looking in `api/app/modules/`, so nothing else lists them:

- `modules/<name>/` is a module with everything it needs on the server in its own folder. Its `__init__.py` has `MODULE`. Use this for a new one. It may import features and shared code, but nothing outside the folder may import from it.
- `modules/ai_assistant_module.py` describes the assistant, whose code is in `ai_assistant/`. It is the only module without a folder.

A module with `city_only=True` is made for particular cities. No other city has it or sees it on its Modules screen; `python -m app.city_modules give <module> --city <slug>` hands it out ([how](SELF_HOSTING.md#modules-made-for-one-city)). A city has it when `core_modules` has a row for it, so the choice is in the city's backups. Its tables exist in every city, empty where it is not used, so that every city's database has the same shape.

In the web app, `web/src/core/registry.ts` finds `web/src/modules/<name>/index.tsx` the same way and loads it when the server lists that module. The file has the module's routes and the permission each needs. Nothing outside a module's folder imports from it, so the web app still builds when the folder is deleted; shared code finds what modules supply with `import.meta.glob`. ESLint enforces it (`web/eslint-rules/moduleFolders.js`). The one exception is in `web/eslint.config.js`: Reservations uses pages of Calendar. Code that several modules use belongs in `core/`, or in `public/` if only residents' pages use it.

The rest of `web/src/` is in three folders:

- `core/` has what several modules use (requests, dialogs, tables, form parts, rich text, the billing screen) and what the workspace needs to start: the shell, routing, and the pages everyone signed in has, which are Action Items, My Account and Help.
- `admin/<screen>/` has the screens of site administration, such as users, backups and integrations. `admin/routes.ts` says who may open each and loads it when it is opened. Only `main.tsx` imports from `admin/`; ESLint enforces that too. It hands the screens to the shell, so residents' pages never load them.
- `public/` has the public pages that belong to no single module.

Two more files in that folder load without being asked for by name:

- `site.tsx` has what every page may show: icons, links in the footer and menus, a floating button on the public site, and the public pages of the older modules, loaded when they are opened. See `web/src/core/siteParts.ts`. A module made for one city uses `public.page` for its page instead, because these pages are offered in every city's settings.
- `account.tsx` has what the module adds to My Account. See `web/src/core/myAccount/accountParts.ts`.

A module can also add to these shared screens and jobs, each through a field of `CivicModule`. `public.cards` is the field `cards` of its group `public`:

| To add | Set |
| --- | --- |
| A section of the home page that closes with the module, with its address for the assistant and previews of links to it | `public.cards` |
| A page on the city's website, with a card on the home page | `public.page`, and `web/src/modules/<name>/PublicPage.tsx`. It is at `/services/<name>` |
| Results in the public search | `public.search` |
| Something to rent on the Reservations & Rentals page | `web/src/modules/<name>/reserve.tsx`; see `web/src/modules/reservations/moduleRentals.ts` |
| Figures on the public transparency page, or a table on the performance page | `public.figures`, `public.performance` |
| Names that nobody else may comment under | `public.official_names` |
| A list on a resident's My Account page | `account.items`. For a design of its own, `account.lists`, each with its totals, drawn by `web/src/modules/<name>/account.tsx` |
| Something to do when a person verifies their email address | `account.email_verified`, in the same transaction |
| A topic people can sign up to be emailed about | `alerts.topics` |
| A choice of who is emailed about an event | `alerts.groups`; name the events `<group>_<event>`. Choosing takes `<group>.manage`, or the permission in `alerts.chosen_with` |
| Events for outbound webhooks | `alerts.webhooks` |
| Messages that are not sent once the module is off | `alerts.own_events` |
| Items under the staff bell | `alerts.bell`, and `actionLabels` in `site.tsx` |
| Work that is late after some days, for the deadline alerts and their daily email | `alerts.deadlines`. A fault here fails the whole list, so that nobody is told nothing is late |
| Things residents pay for online | `billing.payables` |
| Types of bill it issues: who handles them, whether residents may look them up, late fees, what is checked, what their papers and emails say, and accounts whose balance follows them | `billing.bill_kinds`, read through `payments/bill_kinds.py` and `payments/account_balances.py`. `payments/` keeps the bills |
| Fees charged without a bill, in the reconciliation report | `billing.fee_lines` |
| A page elsewhere where people pay | `billing.payment_page`. The city's own, in the Stripe settings, comes first |
| Permits that come with a purchase | `billing.sold_permits`, with the `PermitSales` offer |
| Files in storage | `files.stored`, and `files.folders` for what the storage screen calls their folders; `files.embedded` for files named only in text; `files.saved_copies` for files made from a table's rows and named in no column |
| PDFs the accessibility tools list, repair and publish as web pages | `files.pdfs`; `public.accessibility_warnings` for what staff must still correct |
| Work once a day or every minute, or that waits in a queue | `jobs.daily`, `jobs.minute`, `jobs.queue`; see [Background work](#background-work) |
| Copies for people to read in a backup | `readable_copy` |
| Old records a city can have deleted | `retention`, with a setting in the backup policy |
| A place in the starting sets of modules | `presets` |
| Examples for a new city, and what counts as its first content | `add_samples`, `content_tables` |
| A limit on requests, or an upload without an account | `rate_limits` (`*` in an address is any one part, such as an id), `public_uploads` |
| A screen where staff save more than 1 MiB of text | `long_texts` |
| Something the AI assistant can do | `assistant_tools` |
| Something other modules may use | `offers`; see [When one module uses another](#when-one-module-uses-another) |
| Help guides | `help_docs/` in the module's folder. Only cities that have the module see them |
| Addresses that close with a feature switch | `routes` in that entry of `features` |

Shared pages, except the deadline alerts, ask a module through `answer_of` (`registry/module_answers.py`), so one that fails is left out, logged and sent as an error alert while the rest of the page still shows. Shared code asks every module for what it supplies and does not name one. `tests/rules/test_module_names.py` fails when it does. Every feature a city can turn off is a module of this kind. Only the AI assistant is not: its code is in `ai_assistant/`, because shared code and every module's tools use it. `tests/fixtures/modules/garden_plots/` is a small made-up module that the tests add and use without a change to shared code.

Code every city needs, such as sign-in, users, payments and backups, is not a module. It is included directly in `main.py`.

Some areas of that shared code are split by job; import each name from the module that owns it:

- `auth/`: `config.py` (cookies, demo mode), `roles.py`, `passwords.py`, `two_factor.py`, `platform_support.py`, `sessions.py` (who is signed in and what a request requires), `tokens.py` (personal access tokens, with their routes in `token_routes.py`), and `schema.py`. The sign-in, registration and password routes are in `sign_in/`.
- `modules/permits/` has a package for each part of the work: `applications/`, `catalog/`, `compliance/`, `contractors/`, `documents/`, `fees/`, `inspections/`, `parcels/`, `renewals/`, `reports/`, `review/` and `status/`. At its top are what they share: `access.py` (one permit's own row, and who may see it), `loading.py` (the line of a permit in a list, and the full record of one), `edits.py` (what staff change) and `notices.py`. `status/allowed.py` says what each status may become; `move_permit` in `status/changes.py` makes every change. The routes are put together in `all_routes.py`.
- `ai_assistant/`: `conversation.py` (asks the model and runs its tools), `providers.py` (calls the model, within the daily budget), `provider_formats.py` (each provider's request and reply), `prompts.py` (what the model is told), `streaming.py` (sends the answer as it comes), `confirmations.py` (signs and runs proposed changes), `provider_settings.py`, and `queries.py` for its SQL. The routes are in `routes.py` and `settings_routes.py`. A feature that wants a report written uses `staff_reports.py` and nothing else from it.
- `mcp/`: an experimental MCP server at `/api/mcp`, which lets an outside AI program use the assistant's tools with a personal access token. Both are off unless `ENABLE_EXPERIMENTAL_FEATURES` is set.
- Webhooks: `messages/webhooks.py` is the settings and queues events; `messages/webhook_delivery.py` sends them.
- Stripe: `payments/stripe_api.py` holds the settings and sends requests; `payments/` starts a checkout and records what Stripe collected. What can be paid for is in each feature's `online_payments.py` (bills: `payments/bill_checkout.py`), or a module's own folder, listed in `billing.payables` of its `CivicModule` using the types in `registry/payable.py`.
- Permits that come with a purchase, such as a rental, are issued and revoked through the `PermitSales` offer (`modules/permits/status/sold_permits.py`).
- A file somebody else may later open: `document_privacy.without_private_details` removes the place of a photo and the author of a document, or refuses the file and says what to send instead.
- A program that reads a file somebody sent is started with `child_process.run_limited`: it is stopped when it takes too long or answers with too much, and it is the first to go when memory runs out.
- PDFs: `pdf/` checks, reads (with OCR in `ocr.py`) and builds them; both folders open a stored or uploaded PDF only in a separate process with time and memory limits (`app/processes/separate_process.py` starts `document_worker.py`, or `pdf_accessibility/repair_worker.py`); `pdf_accessibility/` repairs stored ones and publishes web versions, and knows them only through `Files.pdfs`.
- Email: `messages/mail.py` queues messages, `messages/mail_server.py` holds the saved server settings and SMTP delivery, and `integrations/` is the provider settings screens.

### When one module uses another

A module may be off, or its folder may be gone, so no module imports another. What one may use of another is an offer:

1. `registry/offers.py` has a frozen dataclass for each kind, made of typed functions, and the types those functions take.
2. The module that does the work lists one in `CivicModule.offers`. Its functions take the caller's connection, so both changes are saved together.
3. The module that uses it asks `registry.find_offer(<the class>)`, and carries on when the answer is None. A page leaves that part out. An action that cannot do without it answers 404.

`find_offer` answers None when the other module is off. Pass `even_if_off=True` to finish what began while it was on, or to read what it still holds; the answer is then None only when the module is not in the app. An offer does not check permissions: the route that uses it does.

Shared code uses `CivicModule`'s other fields instead, which ask every module. An offer comes from one module at most, unless its class says `from_several`; `find_offers` then answers with all of them.

## Loading and saving in the web app

What a page has loaded is kept by its address in one place, `web/src/core/loaded.ts`, which is a thin layer over [TanStack Query](https://tanstack.com/query). A page that opens again shows what it had and asks again behind it. Two parts that need the same address ask once. An answer to an older search is never shown.

```ts
const posts = useRows<BlogPostOut>(`/api/blog/posts${query}`);   // posts.data, posts.error, posts.loading, posts.reload
const settings = useApi<BlogSettingsOut>(open ? '/api/blog/settings' : null);   // null: nothing is asked yet

await api(`/api/blog/posts/${id}`, { method: 'DELETE' });
await refresh('/api/blog');   // everything on screen whose address begins so is asked again
```

- Signed in: `useApi`, `useRows` (every row of a list) and `usePages` (a page at a time), in `core/useApi.ts`. Public pages: `usePublicApi`, `usePublicRows`, `usePublicPages` and `usePublicFeed`, in `core/usePublicApi.ts`.
- Do not copy `data` into state. Work out what is shown from it while rendering (`listOf(posts.data)` is an empty list until the rows are here).
- After a save call `refresh` with the start of the feature's addresses. Do not pass reload functions down. When the assistant changes something, everything on screen is asked for again by itself.
- A form is a component of its own, shown once the data is here, and fills its first state from it. Load it with `once: true`, so that what somebody types is not replaced.
- A search box waits with `useSettled(q.trim(), 150)`. With `keep: true` the last results stay until the next are here, and `stale` says so.
- Several loads that a page shows as one: `together(a, b)`.
- `api()` and `publicFetch()` are for saving, and for asking once when somebody presses a button.

## Forms in the web app

A form keeps its values with [React Hook Form](https://react-hook-form.com), through `useAppForm` in `web/src/core/form.ts` and `<Form of={form}>` in `core/Form.tsx`.

```tsx
const form = useAppForm({
  values: { title: post.title, pinned: post.pinned },   // what is saved now, or the blank form
  record: post.id,                                      // another record starts afresh
  send: (values, { changes, opened }) => api<BlogPostOut>(`/api/blog/posts/${post.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened }),
  done: () => refresh('/api/blog'),                     // close, refresh, say that it is saved
});

<Form of={form} className="form-stack">
  <Field label="Title" required><input {...form.register('title')} /></Field>
  <BusyButton type="submit" className="btn primary" busy={form.busy}>Save</BusyButton>
</Form>
```

- The form belongs to the component that draws it. A hook does not hand its fields to a page one by one.
- Call the fields what the API calls them, so that an error from the server marks the right one.
- `send` throws what is wrong (`validationError`, `amountError`) before it asks the server. It returns `NOT_SENT` when a question was answered with No.
- `blankAfter` is for a form that adds things. `guarded: false` is for one whose typing is never worth a question.
- What the site fills in for the person, such as a saved address, goes in with `form.prefill({ address })`: it is not typing.
- Leaving with something typed asks first, by itself, also when a dialog around the form closes.
- Never call `reset` of React Hook Form: with the React Compiler the fields would keep their old text. `form.startOver()` puts back what is saved.
- Draw from a value with `useWatch({ control: form.control, name })`, never with `watch`.

## Addresses in the web app

React Router moves both the public site and the workspace. The address is the only copy of where the person is: a page reads its tab and its open record from it, with the hooks in `web/src/core/address.ts`, and holds neither in state. So Back, a reload and a link in an email all show the same thing.

- A module lists its pages in `index.tsx`, with the address of each as React Router writes it: `agendas/:agendaId`. `core/shell/resolveRoute.ts` finds the page and checks the permission. An address that a page used to have stays in the list with `movedTo`.
- A press on a row only changes the address. The record opens because the address names it. That way `core/LeaveGuard.tsx` can ask about unsaved changes before anything on screen has changed.
- A move that follows a save passes `{ saved: true }`, because nothing is left to ask about.
- A test opens a page at its address: `render(<RecordsPage />, { at: '/app/records-repo/7' })`.

## Layers

Each module or package directly under `api/app/` is in one layer, and may import its own layer and the ones below it:

| Layer | What belongs there |
| --- | --- |
| App | What puts features together: `main.py`, the worker and background loops, `modules/`, the AI assistant, search, notifications, backups |
| Features | One subject each: the modules in `modules/`, and what every city has, such as `payments/`, `docs/` and `sla.py`. A module never imports another |
| Services | What features share: `auth/`, `registry/`, `site_settings/` (city name, time zone, logo, colors, alert banner, home page text), the PDF tools, email, the outbox, webhooks, rate limits |
| Core | What everything uses, such as `db/`, `tenancy.py`, `storage/`, `audit/` and `values/money.py` |

Files at the top of `api/app/` are either started by themselves (`main.py`, `worker.py`, `city_modules.py`, `upgrade_check.py`), or one subject that needs no folder. Shared code is in packages, each with a first line that says what belongs there:

| Package | What is in it |
| --- | --- |
| `refusals.py` | Why something was not done, as errors that know nothing of HTTP |
| `values/` | One kind of value each: dates, the city's time, money, addresses, phone numbers, and the errors that name a field |
| `text/` | The words for stored codes, search words, text that outsiders wrote |
| `db/` | The connection pool, rows, locks, and what a request has read already |
| `saving/` | Asking first, two people who edit one record, one-row statements |
| `schema_changes/` | The kinds of migration, and the tables that all cities share |
| `answers/` | The bases of the response models, paging, spreadsheets |
| `credentials/` | Encrypting saved secrets, and masking them |
| `processes/` | Running work on uploaded files in a separate process |
| `other_sites/` | Calling outside services and reading other websites |
| `monitoring/` | Logs, basic numbers, when each daily job ran |
| `registry/` | The modules: what each can supply, their switches, offers, and what their assistant tools share |
| `limits/` | How often somebody may ask |
| `messages/` | Email, text messages and webhooks |
| `subscriptions/` | Who signed up for what, announcements, the newsletter |
| `people/` | Residency, saved contact details, names shown to the public |
| `accounts/` | Users, My Account, notifications, the audit log's screen |
| `setup/` | What is done to a server or city before it serves anybody |

`[tool.importlinter]` in `pyproject.toml` lists every name by layer, and `lint-imports` fails on an import that goes up or makes a loop. A new package needs a line there. `tests/rules/test_import_boundaries.py` runs it. There are no exceptions: move the shared code down a layer, or have the feature register what the other code needs, as `StoredPdfKind` and `PayableKind` do. That rule covers Python imports only.

**Tables:** only the feature that owns a table writes to it, and only the owner's module reads it. The owner is whichever one creates the table. Every module may read the accounts, the audit log, the list of modules and the bills. To use another feature's data, call one of its functions and pass your connection, so that changes are saved together: `payments/bill_queries.py`, `integrations/queries.py` (settings of outside services) and `auth/session_queries.py` are examples. If the owner is a module, use [what it offers](#when-one-module-uses-another). `tests/rules/test_table_owners.py` checks writing, and `table_writes.txt` lists the few writes that still break the rule. `tests/rules/test_table_reads.py` checks reading. No other feature reads the `site_settings` table directly: use `site_settings/queries.py`, such as `load_city_title`.

### Inside a feature

A file with routes checks the request and the permission and runs no SQL: `tests/rules/test_sql_in_routes.py` refuses it. The SQL is in a query module beside it, named `queries.py` or `*_queries.py` (`saving/writes.py` builds one-row statements). A query function takes the connection, so that the route or the rule decides what is saved together. Rules that more than one route needs, or that the assistant shares, are in a module of their own. `modules/spots/` is a good example. A route that takes a file is a plain `def`, which FastAPI runs in a thread. A database call from an `async` function makes every other request wait, and a test that makes one fails.

A rule that refuses raises a kind of `Refusal` from `refusals.py`, such as `NotFound` or `Conflict`, with a sentence for the person who asked. `answers/refused.py` is the only place that turns one into an answer to a request; the assistant and the background jobs catch it and use the same sentence. Ruff refuses FastAPI's `HTTPException`.

What the AI assistant can do is listed by each module in its `tools.py`, or in `ai_assistant/shared_tools.py` for what belongs to none. The work is beside it, in `handlers.py` if it is long. `registry/tool_helpers.py` has what they share. The tool also says what is filled in, which record it changes and who will see the result, so the assistant itself knows nothing about any one tool. A tool that only reads has a `handler`. One that changes data has an `action`, made with `rest_action`, which calls the function the screen's route calls and runs no `INSERT`, `UPDATE` or `DELETE` of its own (`tests/rules/test_assistant_writes.py` checks it). A route cannot be imported by another feature: put its work in a function beside it, as `create_notice` does with `add_notice` in `modules/communications/notices/editing.py` (`tests/rules/test_import_boundaries.py` checks it).

## Database changes

Each feature describes its tables as they were first released, in `TABLES` in its `schema.py` or beside its queries. `setup/new_city.py` makes them in every city, including those that have the module off, and records them in `schema_migrations` as version `0000`, or `<module>:0000`. They change after that only when old migrations are [folded](RELEASE_PROCESS.md#folding-old-migrations) into them: `tests/rules/test_schema_baseline.py` compares them with a recorded hash. Every later change, including a new table, is a migration: in the module's `migrations` if the module owns the table, otherwise in `migrations.py`. Each numbers its own from `0001`, recorded as `0001` or `<module>:0001`. The migrations from before 1.0 were put into the starting tables and deleted, but cities of that time have their numbers recorded and would pass over a new migration with one of them. So the shared list goes on from `0006`, and a module that had migrations goes on after its last (`tests/support/migrations.py`; a test checks it). A new city gets the tables and then every migration, so it goes through the same steps as an existing one.

A module that is added to the app later gets its tables, and the rows it starts with, when the app next starts. A module that is taken out keeps its tables and records in the cities that had it.

A table cannot be made with a foreign key to another module's table, since either module may be missing. The module lists it in `table_links` instead, and it is added once both tables are there. The column is emptied when the other row is deleted.

Add a new table or column to the backup tables too (`tests/rules/test_database.py` checks this). When an older backup is restored, a column it does not have takes its default. A migration that changes data can set `repeat_on_restore`, to run again on what was restored. If it also makes an index that older rows may break, it takes the index away first in `make_way`, as `OneOfEach` in `schema_changes/unique_names.py` does. A migration that renames, converts or removes a column brings the old one back in `make_way` and names it in `older_columns`, so that an older archive fills it and the migration converts it again.

The database itself refuses unknown statuses and types, negative amounts and references to missing rows. A new status or type needs a migration that widens its rule before any code writes it.

`site_settings` holds what the whole website uses. `agenda_preferences` holds only the settings of agendas.

A migration that stored data can stop also has a `check`, which lists the rows in its way and only reads. `scripts/deploy.sh` runs these checks for every city, from the new image, before it replaces a running site (`upgrade_check.py`).

The rows a city starts with, such as settings, templates and the first administrator, are added by `add_defaults` when the tables are made, and never again, so what a city deletes stays deleted. `setup/startup.py` does the few things that every start needs: rows for new modules and deadline rules, the server's email settings, deleting expired sessions, and samples on a demo site.

A database from before version `0000` was recorded is refused when the app starts, before anything in it changes, and so is a backup archive from then. So is one that lacks a folded migration, with the name of the release to install or restore into first.

Every amount of money is stored as whole cents, in a column named after its form field (`fee_amount_cents` for `fee_amount`). Requests and responses use text such as `$1,234.50`, read and written by `values/money.py`; the utility settings and balances use numbers of dollars. Only a rate for each unit, such as the price of 1,000 gallons, is a decimal, and what it comes to is rounded to whole cents once (`to_cents`).

## Background work

The API process does it, unless a worker is running (`python -m app.worker`, the `worker` service in `docker-stack.yml`). `background.py` has the loops.

| Work | How often | Where |
| --- | --- | --- |
| Modules' `jobs.minute`: publish scheduled notices, agendas and blog posts | Every minute | `background.py` |
| Daily jobs, in this order: overdue digest, late fees, modules' `jobs.daily` (compliance digest, renewals), off-site backup, retention | Checked every 10 minutes; each succeeds at most once on each date of the city | `background.py`, `monitoring/job_runs.py` |
| Modules' `jobs.queue`: make the PDFs of published agendas, one at a time, with retries | Checked every 10 seconds | `background.py`, `modules/agendas/packet_queue.py` |
| Send saved email, text and webhook messages | Continuously | `messages/outbox.py` |
| Log basic numbers | Every five minutes | `monitoring/metrics.py` |

`background.py` runs the shared jobs itself and asks each module for the rest, so it names none. A module's jobs run only in cities that have it on. A daily run is recorded in `core_job_runs` as `<module>.<job>`, also while the module is off, so switching a module on can take up to a day to start its daily jobs.

A daily job that fails, or is cut off by a crash, is tried again the same day: at most four times, with longer waits between them. After the last one the city's administrators are emailed. So a daily job must be safe to run again after it stopped halfway: save its work and its emails in one transaction, or mark each piece as done.

The first two take a database lock, so only one process runs them at a time. Queue jobs do not, so each piece of work must be claimed before it is started. A worker records a heartbeat in `core_job_runs`, and the API leaves its work alone while that is fresh; if the worker stops, the API takes the work back after about 90 seconds (scheduled jobs at their next check).

PDFs that a request asks for (accessibility checks and fixes, rendering on first download) are still made on the API's side; a long one is typeset in a process of its own, and stored PDFs are read, repaired and counted in short-lived processes with limits. Daily, minute and queue jobs are off under test, and `DAILY_DIGEST_ENABLED` turns all three on or off. With them off, a packet is made when somebody first opens it. Daily and minute jobs are skipped in demo mode; queue jobs are not. `OUTBOX_DISPATCH_ENABLED` controls sending.

To send a message, add it to the outbox on the same connection as the change that causes it, so both are saved or neither is.

## Where new code goes

| You are adding | Put it in |
| --- | --- |
| A route for an existing feature | That feature's package or file in `api/app/`; its router is already registered |
| A new optional feature | `api/app/modules/<name>/` and `web/src/modules/<name>/`; see [Modules](#modules) |
| A staff screen | `web/src/modules/<name>/`, listed in its `index.tsx` |
| A site administration screen | `web/src/admin/<screen>/`, listed in `admin/routes.ts`, with its menu entry in `core/shell/AdminMenu.tsx` and its name in `core/routeMeta.ts` |
| A public page of a module | `web/src/modules/<name>/`, listed in its `site.tsx` or named `PublicPage.tsx` |
| A public page every city has, or that several modules share, such as paying a bill | `web/src/public/`, reached from `home.tsx` |
| A shared component or helper | `web/src/core/`, which imports neither modules nor `admin/` |
| A schema change | A migration, in the module's own `migrations` or in `api/app/migrations.py`; for a table that all cities share, in `api/app/schema_changes/server_tables.py` |
| A change to a screen | Also its guide: in `api/app/modules/<name>/help_docs/` for a module, otherwise in `api/app/help_docs/` |
| A test | See [`tests/README.md`](../tests/README.md) and [`web/src/test/README.md`](../web/src/test/README.md) |

## Decisions

- [Plain SQL](decisions/0001-plain-sql.md)
- [One web process](decisions/0002-one-web-process.md)
- [A schema for each city](decisions/0003-schema-per-city.md)
- [Each rule has one owner](decisions/0004-one-owner-per-rule.md)
- [What comes from a library](decisions/0005-libraries.md)
