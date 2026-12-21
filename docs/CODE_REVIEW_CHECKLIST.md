# DocketHall Comprehensive Code Review Checklist

**Date:** 2026-12-20  
**Reviewed Revision:** `a0cfd84` (`main`)  
**Scope:** Backend Core & Security (`api/app/`), Civic Domain Modules, AI Assistant & PDF/Codification Pipelines, React 19 Frontend & WCAG 2.1/2.2 AA Accessibility (`web/`), Reverse Proxy/Containers (`docker-stack.yml`, `docker-compose.demo.yml`, `web/nginx*.conf`), Operational Scripts (`scripts/`), Static/Integration/E2E Suites (`tests/`, `e2e/`), and CI/CD (`.github/workflows/`).

---

## Executive Summary & Architectural Strengths

DocketHall exhibits an unusually strong baseline engineering and security posture:
- **Baseline Health:** Ruff, `scripts/security_guard.py` (28 AST/structural rules), ESLint, TypeScript (`tsc --noEmit`), all 39 Vitest suites, and the Vite production build pass cleanly.
- **Multi-Tenant & Transactional Foundations:** `_TenantAwarePool` enforces regex-validated `search_path` scoping and transaction cleanup; `TenantStorage` scopes keys under `tenants/<slug>/`; background workers propagate `ContextVar` tenant context; and `staged_object(...)` + `FOR UPDATE` row locks prevent orphaned blobs and booking races.
- **Defense-in-Depth Security:** Zero `dangerouslySetInnerHTML` / `.innerHTML` usage across `web/src/`, strict CSP, DNS-rebinding-resistant SSRF socket pinning (`external_search.py`), sandboxed WeasyPrint (`restricted_weasyprint_url_fetcher`), 600k-iteration PBKDF2-SHA256 + TOTP replay prevention + PKCE/nonce OIDC, single-use HMAC AI confirmation tokens, and hardened non-root read-only containers (`cap_drop: [ALL]`).
- **Accessibility Tooling:** Built-in WCAG theme contrast checker, vague link-text linter, required alt-text prompts, roving-tabindex tablists, `prefers-reduced-motion` / `forced-colors` support, and PDF/UA + veraPDF verification pipelines.

The checklist below tracks **56 concrete, verified issues** (`C1`–`C8` Critical, `H1`–`H18` High, `M1`–`M22` Medium, `L1`–`L8` Low/Hardening) remaining in `HEAD`. Check off (`- [x]`) each item as it is resolved and covered by regression tests.

---

## Critical Severity — Data Loss, Crashes, Financial Breakage & Infrastructure Failures

- [ ] **C1. Multi-Tenant `local_s3` Backups Fail Download (`HTTP 400`) and Are Permanently Deleted by Storage Orphan Purge**
  - **Files:** `api/app/backup/offsite_and_demo.py` (lines 160–185, 204–250, 357–360), `api/app/backup/storage_admin.py` (lines 198–213, 293–306, 380, 407–452), `api/app/storage.py` (lines 424–434)
  - **Issue:** For any non-default tenant (e.g., `citya`), `_get_offsite_s3_client` sets `full_prefix = "backups/citya/"` and returns `TenantStorage`, which stores snapshots at `tenants/citya/backups/citya/dockethall_backup_*.zip`. `TenantStorage.list_objects` returns that raw key:
    1. `download_offsite_snapshot` (`offsite_and_demo.py:244`) checks `clean_key.startswith("backups/citya/")` on the raw key `"tenants/citya/backups/..."`, always rejecting valid snapshot downloads with `HTTP 400 Invalid snapshot key`.
    2. `_scan_storage` (`storage_admin.py:294`) checks `key.startswith(backup_prefix) or key.startswith("backups/")` **without** `_strip_tenant_prefix(key)` (unlike line 297 right below it). Every `local_s3` snapshot older than `grace_hours` is classified as `"orphaned"`, and `POST /api/backup/storage/purge-orphans` permanently deletes all tenant backup snapshots.
  - **Fix:** Normalize keys with `_strip_tenant_prefix(key)` before checking `backup_prefix` / `"backups/"` in `storage_admin.py` (lines 294, 380) and `download_offsite_snapshot`, and avoid redundant `<tenant>` nesting in `TenantStorage`-backed `local_s3` prefixes.

- [ ] **C2. Offsite / User-Less Backup Restore (`include_users=False`) Crashes with `ForeignKeyViolation` on `contractor_licenses.user_id` & Skips `source_object_key` Rewriting**
  - **Files:** `api/app/backup/archive.py` (lines 362–380, 895–914), `api/app/backup/offsite_and_demo.py` (line 345), `api/app/permits/schema.py` (lines 303, 311), `api/app/backup/storage_admin.py` (`_KEY_REF_SPECS`)
  - **Issue:** All scheduled/manual offsite backups exclude `users.json` (`include_users=False`). During `POST /api/backup/import` without `users.json`, `user_id_fk_cols` (`archive.py:895–898`) omits `"user_id"`, which is a foreign key on `contractor_licenses` (`REFERENCES users(id) ON DELETE SET NULL`). Any contractor linked to a non-default user causes `psycopg.errors.ForeignKeyViolation` mid-restore, aborting disaster recovery. Additionally, `accessible_html_companions.source_object_key` is omitted from `object_key_cols` / `_OBJECT_KEY_COLUMNS` / `_KEY_REF_SPECS`, leaving cross-tenant restores pointing to the source tenant's S3 prefix.
  - **Fix:** Null out missing `contractor_licenses.user_id` values when `not has_users`, and register `source_object_key` in `archive.py` and `storage_admin.py`.

- [ ] **C3. Staff Complaints Queue & Mutations Crash with `500 InFailedSqlTransaction` Whenever Any Complaint Has a Linked `code_section_id`**
  - **Files:** `api/app/complaints/helpers.py` (lines 270–316), `api/app/complaints/public.py` (lines 355–386), `api/app/complaints/routes.py` (lines 176, 290, 359)
  - **Issue:** `_batch_fetch_linked_code_sections` queries non-existent columns `title_num, title_name, chapter_num, chapter_name, section_num, section_title` from `code_sections`, and `_fetch_linked_code_section` queries non-existent `c.chapter_number` from `code_chapters` (actual column: `code_prefix`). Both catch `except Exception:` on the shared connection **without a savepoint (`with conn.transaction():`)**, leaving `conn` in `TransactionStatus.INERROR` and crashing `GET /api/complaints` (`list_complaints_staff`) and rolling back `update_complaint` / `add_reinspection`.
  - **Fix:** Query actual `code_sections` / `code_chapters` columns (`s.section_number`, `s.title`, `s.summary`, `c.code_prefix`, `c.title`) inside a `with conn.transaction():` savepoint.

- [ ] **C4. All Three Payment Flows in `UtilityBillingWorkspace.jsx` Call Non-Existent or Incompatible Backend Endpoints**
  - **Files:** `web/src/modules/utilities/UtilityBillingWorkspace.jsx` (lines 86, 193–199, 212–215, 273–608), `api/app/payments/stripe_routes.py` (lines 160, 368), `api/app/payments/bills.py` (lines 972–976, 1068)
  - **Issue:**
    1. Line 86 fetches `/api/payments/public/config` (404; actual route is `/api/payments/config`) and swallows the error into `{ enabled: false }`, permanently hiding the `"Pay Online"` button.
    2. Line 214 POSTs to `/api/payments/create-checkout-session` (404; actual route is `/api/payments/checkout`).
    3. Lines 193–199 POST `{ amount: payAmount, ... }` to `/api/payments/bills/${id}/record-payment`, whereas `RecordPaymentIn` requires `payment_amount`, causing HTTP `422` on every manual utility payment in this view.
    4. Multiple buttons/tables in `UtilityBillingWorkspace.jsx` use undefined Bootstrap classes (`btn-primary`, `btn-secondary`, `btn-sm`, `data-table`) instead of `app.css` classes (`btn primary`, `btn sm`).
  - **Fix:** Update the two URLs to `/api/payments/config` and `/api/payments/checkout`, send `payment_amount: payAmount.trim()`, and replace Bootstrap class names with `app.css` equivalents.

- [x] **C5. Nginx `set_real_ip_from 127.0.0.1` & `$trusted_proxy` Never Match Inside Container Bridge Namespace — Global Rate-Limit DoS, Lockout Collapse & `X-Forwarded-Proto: http` Regression**
  - **Files:** `web/05-trusted-proxies.sh`, `web/Dockerfile`, `web/nginx.conf`, `web/nginx.demo.conf`, `docker-stack.yml`, `docker-compose.demo.yml`, `scripts/install-vps.sh`
  - **Resolved:** Added `/docker-entrypoint.d/05-trusted-proxies.sh` to inject strictly validated `WEB_TRUSTED_PROXIES` CIDRs and (only when `TRUST_DOCKER_HOST_GATEWAY=true` behind loopback port binding or `dockethall-firewall.sh` with `PartOf=docker.service`) the exact `/32` or `/128` container host-bridge gateway IP into `/tmp/trusted_proxy_geo.conf` and `/tmp/trusted_real_ip.conf`; kept `TRUST_DOCKER_HOST_GATEWAY=false` by default in `docker-stack.yml`.

- [x] **C6. In-App VPS Upgrade (`install-vps.sh` + `upgrade.sh` + `deploy.sh`) Silently No-Ops Container Updates, Lacks `release-signing-key.asc`, & Misuses Multi-Entry `FETCH_HEAD`**
  - **Files:** `scripts/release-signing-key.asc`, `scripts/install-vps.sh`, `scripts/upgrade.sh`, `scripts/deploy.sh`
  - **Resolved:** Prioritized `CIVICDESK_UPGRADE_COMMIT` unconditionally in `deploy.sh`, persisted `sha-${FULL_COMMIT}` to `upgrade.env` (and any secondary `/etc/civicdesk/stacks/*.env` stacks) after successful deployment in `upgrade.sh`, committed `scripts/release-signing-key.asc` (`968479A1AFF927E37D1A566BB5690EEEBB952194`), and updated `upgrade.sh` to fetch, GPG-verify, and fast-forward merge an explicit `origin/${UPGRADE_BRANCH}` ref instead of `FETCH_HEAD`.

- [x] **C7. `deploy.sh` Unconditionally Sources `/etc/civicdesk/upgrade.env`, Clobbering `provision-city.sh` Multi-City Variables & Causing `403` CSRF Lockout**
  - **Files:** `scripts/deploy.sh`, `scripts/provision-city.sh`, `scripts/install-vps.sh`
  - **Resolved:** Scoped stack env loading in `deploy.sh` (`/etc/civicdesk/upgrade.env` only for `STACK_NAME=civicdesk`, `/etc/civicdesk/stacks/${STACK_NAME}.env` for secondary stacks) while preserving caller-supplied environment variables over file defaults; prefixed `ADMIN_PW_OUT` with `${CIVICDESK_SECRET_PREFIX}`; persisted per-stack `.env` + loopback firewall rules and collision-free `FRONTEND_SUBNET` probing in `provision-city.sh`.

- [ ] **C8. `tests/test_rate_limit_parity.py` Is a Vacuous No-Op Under FastAPI `0.168+`, Masking Unthrottled `100m` Anonymous `POST /api/pdf/public/remediation-requests`**
  - **Files:** `tests/test_rate_limit_parity.py` (lines 74–96), `api/app/pdf_companions.py` (lines 666–699, 1105–1160), `api/app/rate_limit.py` (lines 60–237), `web/nginx_rate_limits.conf` (lines 62–83), `web/nginx.conf` (lines 224–239)
  - **Issue:** Under FastAPI `>=0.168`, included routers on `app.routes` are `_IncludedRouter` objects rather than `APIRoute`. `test_rate_limit_parity.py:75` skips non-`APIRoute` entries, checking **0 included routes**. Consequently, unauthenticated `POST /api/pdf/public/remediation-requests` (which inserts DB rows and sends emails) shipped with **zero FastAPI/Nginx rate limits** and matches `nginx.conf:224` (`client_max_body_size 100m; proxy_request_buffering off;`). Public `GET /api/pdf/public/companions*` also lacks rate limits and executes N+1 SQL queries (`pdf_companions.py:1115–1122`).
  - **Fix:** Traverse `effective_route_contexts()` + recursive dependency names in `test_rate_limit_parity.py` (asserting `checked_count > 0`), add rate limits + `128k` body limit for `/api/pdf/public/remediation-requests` and `/api/pdf/public/companions*`, and batch the SQL lookup in `list_public_companions`.

---

## High Severity — Security/Privacy Leaks, Financial Errors, RBAC Bugs & UX/A11y Blockers

- [x] **H1. Stripe Payments Rejected (`HTTP 400`) & Unrecorded After Capture If Balance Increases Mid-Checkout, Overpayments Misrecorded, & ACH (`async_payment_succeeded`) Ignored**
  - **Files:** `api/app/payments/stripe_routes.py`
  - **Resolved:** Recorded actual `paid_amount_cents` on `bill` and `permit` Stripe checkouts (transitioning cleanly to `'partial'` / partial `permit_fee_entries` credit if new fees accrued mid-checkout, and recording exact Stripe payout amounts on overpayment), added `checkout.session.async_payment_succeeded` handling for delayed-settlement ACH payments, and made duplicate `409` webhook deliveries idempotent.

- [x] **H2. `_parse_cents` Sums Every Number in Free-Form Fee Strings, Overcharging Citizens**
  - **Files:** `api/app/payments/schema.py`
  - **Resolved:** Rewrote `_parse_cents` using exact `Decimal` rounding over `+`-delimited segments so `$`-prefixed or leading amounts are parsed cleanly (`"$50.00 + $100.00 deposit"` → `15000`) without summing trailing prose numbers (`"$50.00 for 4 hours"` → `5000`, `"$25.00 (ages 6-12)"` → `2500`), while rejecting negative amounts and >2 decimal digits (`"12.345"` → `0`).

- [x] **H3. Missing `email_verified` Verification Flow Breaks Pre-Provisioned M365 SSO, Blanks Out My Account Email Input, & Hides Citizen Records**
  - **Files:** `api/app/auth.py`, `api/app/my_account.py`, `api/app/users.py`, `api/app/rate_limit.py`, `web/nginx_rate_limits.conf`, `web/src/core/MyAccountPage.jsx`, `web/src/core/UsersPage.jsx`, `web/src/home.jsx`
  - **Resolved:** Added `email_verification_tokens` (24-hour single-use tokens bound to `(user_id, email)` to prevent email-swap hijacking), `POST /api/my-account/verify-email/request`, `POST /api/users/{id}/send-verification-email`, and rate-limited `POST /api/email-verification/confirm` (plus automatic verification emails on registration/user creation when `APP_BASE_URL` is set, and automatic verification on matching `confirm_password_reset`); updated `/api/my-account/summary` to always return the user's own profile `email` + `email_verified` flag while keeping email-matched record queries gated on `email_verified`; wired verification UI in `MyAccountPage.jsx`, `UsersPage.jsx`, and `home.jsx`.

- [ ] **H4. `_validate_permissions` Unpacks Dict Keys `("key", "label")`, Making `complaints.view_private` Unassignable (`HTTP 400`)**
  - **Files:** `api/app/users.py` (lines 30–43), `api/app/modules/complaints_module.py` (line 106)
  - **Issue:** `CivicModule.permissions` contains `{"key": ..., "label": ...}` dicts, so `for perm_key, _ in getattr(mod, "permissions", ()):` unpacks the literal dict keys `"key"` and `"label"`. Because `complaints.view_private` is opt-in and absent from `ROLE_PRESET_PERMISSIONS`, assigning `complaints.view_private` to any user fails with `HTTP 400 Invalid permission(s): complaints.view_private`.
  - **Fix:** Extract `p["key"] if isinstance(p, dict) else p[0]` in `_validate_permissions`.

- [ ] **H5. Unapproved Draft Meeting Minutes Leaked Publicly via `search_agendas` (Public AI Assistant) and Global Public Search**
  - **Files:** `api/app/ai_assistant/exec_agendas_cms.py` (lines 496–595), `api/app/search.py` (lines 167–218)
  - **Issue:** Public minutes routes enforce `minutes_status == 'approved'`. However, both `search_agendas` (exposed to unauthenticated `/api/ai/public/command` and non-manager staff) and `GET /api/public/search` only check agenda finalization, searching and returning verbatim excerpts from `uploaded_minutes_text` and `agenda_items.minutes_notes` on unapproved draft minutes.
  - **Fix:** Require `COALESCE(a.minutes_status, 'draft') = 'approved'` before matching or extracting snippets from `uploaded_minutes_text` / `minutes_notes` for public and non-`agendas.manage` callers.

- [ ] **H6. Public Accessible HTML Companions Leak Embargoed/Expired Notices & Unpublished Code Chapters, Plus Cross-Module RBAC & Empty-Body QA Checklist Bypass**
  - **Files:** `api/app/pdf_companions.py` (lines 467, 483, 525–540, 581, 608, 821–880), `api/app/notices.py` (lines 253, 319)
  - **Issue:**
    1. `_is_parent_publicly_visible` checks `scheduled_publish_at <= now()` on `city_notices`, but `notices.py` sets `scheduled_publish_at = NULL` when `is_published = TRUE` with a future `publish_at`, and omits `expires_at >= CURRENT_DATE` and `is_public_card_enabled("notices")`, leaking embargoed and expired notices at `/api/pdf/public/companions/notice/{id}`.
    2. For `codification`, `_is_parent_publicly_visible` checks only `code_sections.is_published`, ignoring unpublished parent `code_chapters`, unpublished ancestor sections, and `is_public_card_enabled("codification")`.
    3. Staff endpoints (`get_companion`, `upsert_companion_draft`, `approve_companion`, `upsert_pdf_triage`) only check `require_permission("agendas.manage", "settings.manage")`, letting an agendas-only clerk view internal `record` companions and approve/exempt PDFs in other modules.
    4. `approve_companion` accepts `body: CompanionApproveIn | None = None` and skips `_REQUIRED_CHECKLIST_KEYS` validation when `body` is omitted.
  - **Fix:** Match each module's full public visibility predicates (including `is_public_card_enabled`), enforce per-`source_type` module permissions, and make `body: CompanionApproveIn` required.

- [ ] **H7. Confidential Complainant Two-Way Messages Exposed Unauthenticated via `/api/complaints/public-lookup`**
  - **Files:** `api/app/complaints/public.py` (lines 124–230), `api/app/complaints/enforcement.py` (lines 428–438)
  - **Issue:** `GET /api/complaints/public-log` publicly lists every `complaint_number` (including its 8-hex suffix). Anyone can pass that number to unauthenticated `GET /api/complaints/public-lookup?number=...`, which returns all non-internal `complaint_messages` and message snippets in `complaint_activity_log`, exposing identifying complainant correspondence protected under confidential complaint rules.
  - **Fix:** Omit `messages` and redact `action == 'message'` activity notes on unauthenticated `public_complaint_lookup` (restricting message threads to authenticated `GET /api/complaints/mine` owners and `complaints.manage` staff).

- [ ] **H8. Internal Staff Permit Review/Routing Notes Leaked to Applicants in Permit PDFs & Workflow Steps, and Staff Contractor Notes Leaked via `/api/permits/contractors/mine`**
  - **Files:** `api/app/permits/documents.py` (lines 552, 631–638), `api/app/permits/workflow_and_inspections.py` (lines 169–201), `api/app/permits/imports_and_contractors.py` (lines 547–557, 639–708, 730–780), `api/app/permits/helpers.py` (lines 291–303, 673)
  - **Issue:**
    1. `GET /api/permits/{permit_id}/pdf` loads the permit with default `include_internal=True`, rendering internal `Staff Review Notes` into the applicant-accessible PDF.
    2. `send_permit_for_review` marks `body.message` as `is_internal = TRUE` in `permit_messages` but copies the same text into `permit_workflow_steps.notes`, which is returned unredacted to applicants.
    3. `/api/permits/contractors/mine*` returns `_row_to_contractor(row)` including internal staff `notes` to contractor users.
  - **Fix:** Pass `include_internal=has_permission(user, "permits.manage")` in permit PDF endpoints, redact internal workflow routing notes when `not include_internal`, and strip staff `notes` from `/contractors/mine*` for non-managers.

- [ ] **H9. Agenda Minutes PDF S3 Cache Key Hashes Non-Existent Item Keys, Serving Stale Pre-Meeting Minutes PDFs**
  - **Files:** `api/app/agendas/packets_and_comments.py` (lines 78–127), `api/app/agendas/helpers.py` (lines 253–271)
  - **Issue:** `_agenda_pdf_cache_key` hashes `motion_text`, `moved_by`, `seconded_by`, `vote_tally`, `action_taken`, and `discussion_notes`, none of which exist on `_load_agenda` item dicts (actual keys: `minutes_action`, `minutes_motion_by`, `minutes_second_by`, `minutes_vote`, `minutes_notes`, `minutes_roll_call`, `ordinance_number`). After `prewarm_finalized_agenda_pdfs_async` caches `minutes_<fp>.pdf` upon agenda finalization, recording motions and roll-call votes during the meeting does not change the cache key, serving stale empty minutes PDFs.
  - **Fix:** Hash the actual `minutes_*` and `ordinance_number` item fields in `_agenda_pdf_cache_key`.

- [ ] **H10. Extended AI Tool `update_todo` Deterministically Crashes with `UnboundLocalError`**
  - **Files:** `api/app/ai_tools_ext/exec_civic.py` (lines 136–173)
  - **Issue:** Line 169 calls `_touch_agenda(conn, ag_id)` inside the `update_todo` branch (`WHERE agenda_id IS NULL`), where `ag_id` is never defined, raising `UnboundLocalError` on every invocation.
  - **Fix:** Remove the `_touch_agenda(conn, ag_id)` call from `update_todo`.

- [ ] **H11. Cross-User Offline Draft Contamination & Auto-Sync Leak on Shared Devices in Field Inspector Mode**
  - **Files:** `web/src/modules/permits/FieldInspectorPage.jsx` (lines 197–199, 241, 303–307), `web/src/public/AuthModal.jsx` (lines 135–138, 187–200), `web/src/core/api.js` (lines 27–67)
  - **Issue:** `FieldInspectorPage` stores cached queues, parcels, and offline inspection drafts in global `localStorage` keys unkeyed by `user.id` or tenant, and `AuthModal.jsx` never calls `clearClientSessionCaches()` on login/register/demo-login. If User A's session expires on a shared tablet and User B logs in, opening `FieldInspectorPage` online immediately runs `syncAllDrafts()`, submitting User A's offline inspection results and photos under User B's account.
  - **Fix:** Scope inspector storage keys by `<tenant>:<user.id>`, verify draft ownership before auto-sync, and call `clearClientSessionCaches()` on auth transitions in `AuthModal.jsx`.

- [ ] **H12. Field Inspector Offline Photo Drafts Silently Overflow 5 MB `localStorage` Quota and Report False Success**
  - **Files:** `web/src/modules/permits/FieldInspectorPage.jsx` (lines 39–45, 274, 360–403)
  - **Issue:** Full-resolution camera photos are converted to multi-MB base64 data URLs and written to `localStorage` via `writeJsonStorage`, which catches and ignores `QuotaExceededError` while `saveOfflineDraft` unconditionally toasts `"Saved field inspection draft locally (offline-safe)"`, losing all offline inspection data on reload. `syncAllDrafts` also lacks a ref-based re-entrancy lock.
  - **Fix:** Persist offline inspection drafts/blobs in IndexedDB (and/or compress/downscale photos via canvas), surface quota write failures with an error toast, and guard `syncAllDrafts` with `syncingRef`.

- [ ] **H13. Six `<ModalDialog>` Overlays Reference Undefined `.modal-backdrop` and `.modal-card` CSS Classes**
  - **Files:** `web/app.css`, `web/src/core/ModalDialog.jsx`, `web/src/core/RichTextEditor.jsx` (lines 391, 429, 468), `web/src/modules/agendas/AgendaMinutesTab.jsx` (line 509), `web/src/modules/gallery/GalleryPublicTab.jsx` (line 256), `web/src/modules/codification/SectionEditor.jsx` (line 305)
  - **Issue:** Neither `.modal-backdrop` nor `.modal-card` is defined in `web/app.css`, and `ModalDialog.jsx` applies no default positioning. All 6 dialogs render unstyled inline in document flow (often off-screen) while trapping keyboard `Tab` focus.
  - **Fix:** Define `.modal-backdrop` (`position: fixed; inset: 0; z-index: 1000; ...`) and `.modal-card` in `web/app.css`.

- [ ] **H14. Concurrent `attachDialogA11y` Capture Listeners & Docked `AiAssistantBar` `aria-modal="true"` Cause Focus Deadlocks, Dual-Escape Close, and Focus Restoration Loss (WCAG 2.1.2 / 2.4.3)**
  - **Files:** `web/src/core/a11y.js` (lines 114–169), `web/src/core/AiAssistantBar.jsx` (lines 79–82, 310–348), `web/src/core/PublicAiAssistant.jsx` (lines 79–82, 217–244)
  - **Issue:**
    1. Non-backdrop docked `AiAssistantBar` sets `aria-modal="true"` and activates `attachDialogA11y`, trapping keyboard users inside the corner panel and yanking focus away from workspace inputs on `Tab`.
    2. Whenever two `attachDialogA11y` dialogs are mounted simultaneously (any modal opened while `AiAssistantBar` is expanded, or stacked modals in `RichTextEditor` / `GalleryPublicTab`), both capture-phase `keydown` listeners fight on `Tab` (freezing focus on the first element) and both close on `Escape`.
    3. Unmounting the `"Ask City Hall"` launcher button before `attachDialogA11y` runs causes `Escape` to drop focus to `document.body`.
  - **Fix:** Maintain an active modal stack in `a11y.js` so only the topmost modal traps `Tab`/`Escape`, remove modal focus trapping (`aria-modal="true"`) from docked `AiAssistantBar`, and restore focus explicitly to `launcherRef`.

- [ ] **H15. "Skip to Main Content" Links on `/portal` and `/code` Are Non-Functional (WCAG 2.4.1)**
  - **Files:** `web/src/portal.jsx` (lines 75, 90), `web/src/code.jsx` (lines 39, 46)
  - **Issue:** Both skip links call `e.preventDefault(); el.focus();` targeting `<main id="portal-main">` and `<main id="code-main">`, neither of which has `tabIndex={-1}`, leaving focus stuck on the skip link.
  - **Fix:** Add `tabIndex={-1}` to `<main id="portal-main">` and `<main id="code-main">`.

- [ ] **H16. Service Worker (`sw.js`) Offline Crash on `/app/field-inspector` & Nginx `Permissions-Policy: geolocation=()` Breaking "Pin My GPS Location"**
  - **Files:** `web/public/sw.js` (lines 24–36), `web/public/manifest.webmanifest` (line 4), `web/nginx.conf` (lines 144–150), `web/security_headers.conf` (line 20), `web/security_headers.demo.conf` (line 4), `web/src/public/ComplaintsPublicTab.jsx` (lines 224–237, 331–342)
  - **Issue:**
    1. Nginx serves `/app*` with `Cache-Control: no-store`, so `sw.js` never caches the PWA `start_url` (`/app/field-inspector`) and `caches.match(req)` resolves to `undefined` when offline, crashing `event.respondWith`.
    2. `Permissions-Policy: camera=(), microphone=(), geolocation=()` blocks same-origin geolocation, and `ComplaintsPublicTab.jsx` calls `navigator.geolocation.getCurrentPosition` with no error callback, rendering both `"Pin My GPS Location"` buttons silently dead.
  - **Fix:** Ensure `sw.js` always returns a valid fallback `Response` when offline (purging shell cache on logout/401), change `geolocation=()` to `geolocation=(self)`, and add geolocation error feedback in `ComplaintsPublicTab.jsx`.

- [ ] **H17. Nginx `proxy_buffering on` Into RAM-Backed `/var/cache/nginx` (`tmpfs`) Causes `web` Container OOM-Kill on Large Downloads + 60s Snapshot Timeout**
  - **Files:** `web/nginx_rate_limits.conf` (lines 14–28), `web/nginx.conf` (lines 241–255), `docker-stack.yml` (lines 40–43, 59–61), `docker-compose.demo.yml` (lines 22, 32)
  - **Issue:** `/var/cache/nginx` is mounted on RAM-backed `tmpfs` inside a 256 MB (128 MB demo) container, while `proxy_buffering` remains `on` for `/api/backup/export` and `/api/`. Streaming a >200 MB backup or record spools to `proxy_temp_path` in RAM and triggers a container OOM-kill; `/api/backup/snapshots/download` also hits the default 60s read/send timeout.
  - **Fix:** Set `proxy_max_temp_file_size 0;` (and `proxy_buffering off;` on `/api/backup/export` and `/api/backup/snapshots/download` with 300s timeouts).

- [ ] **H18. `dockethall-firewall.service` Lacks `PartOf=docker.service` & `security_guard.py` Missed Synchronous DB I/O Blocking `async def tenant_middleware`**
  - **Files:** `scripts/install-vps.sh` (lines 172–183), `api/app/main.py` (lines 354, 370–385), `scripts/security_guard.py` (lines 113–179, 345–380, 415–486, 560–611)
  - **Issue:**
    1. When `unattended-upgrades` restarts `docker.service`, Docker flushes `DOCKER-USER`; without `PartOf=docker.service`, `dockethall-firewall.service` does not re-apply the port `8080` DROP rule, exposing plain-HTTP `:8080` publicly.
    2. `async def tenant_middleware` (`main.py:374`) calls `tenancy.resolve_tenant_for_request(...)` (which runs synchronous `raw_connection()` SQL queries in multi-tenant mode) directly on Uvicorn's asyncio event loop without `run_in_threadpool`, and `main.py:354` calls `observability.send_error_alert(...)` synchronously on 5xx responses.
    3. `security_guard.py` has bypasses in Rule 12 (indirect sync helpers), Rule 18 (skips `APIRouter(prefix="/api/public")` and `Annotated[...]`), Rules 5/16/17 (cross-file `BaseModel` subclasses & `dict[str, str]` value bounds), and Rules 6/7/9/28 (`from module import func` aliases).
  - **Fix:** Add `PartOf=docker.service` to `dockethall-firewall.service`, offload `resolve_tenant_for_request` and `send_error_alert` from the event loop (`run_in_threadpool` / background worker), and tighten `security_guard.py` AST resolution.

---

## Medium Severity — Logic, Accounting, Multi-Tenancy, UX/A11y, Supply-Chain & Ops

- [ ] **M1. Core Admin UI Chunks (`UsersPage`, `IntegrationsPage`, `BackupRestorePage`, etc.) Fall Outside Nginx `/assets/app/` Auth Guard**
  - **Files:** `web/vite.config.js` (lines 41–50), `web/nginx.conf` (lines 124–151), `web/nginx.demo.conf` (lines 106–133), `web/public/sw.js` (lines 25–36)
  - **Issue:** `vite.config.js` only places chunks matching `/src/modules/` or `CoreShell` into `assets/app/`, emitting 12 `src/core/*Page.jsx` admin bundles into unauthenticated public `/assets/`; meanwhile `sw.js` caches `/assets/app/*` because Nginx uses `no-cache` instead of `private, no-store`.
  - **Fix:** Route non-public `src/core/` admin chunks into `assets/app/`, set `Cache-Control "private, no-store"` on `/assets/app/`, and remove dead `/app.css` and `/js/` Nginx blocks.

- [ ] **M2. Supply-Chain & Release Pipeline Gaps: Unhashed Python Deps, Unsigned GHCR Images, Python 3.12 vs 3.15 Mismatch, & Skipped Release E2E Gates**
  - **Files:** `api/requirements.txt`, `api/Dockerfile` (lines 1, 34–35), `.github/workflows/release.yml` (lines 3–8, 79–163), `.github/workflows/ci.yml` (lines 36, 173, 177), `scripts/deploy.sh` (lines 194–207)
  - **Issue:** `api/requirements.txt` uses floating version ranges without a hash-pinned lockfile; CI tests run on Python `3.12` while `api/Dockerfile` builds on `python:3.15-slim`; `release.yml` overwrites `:latest` without running Playwright E2E, veraPDF, or a container boot smoke check; and `release.yml` never signs images with Cosign despite `deploy.sh` supporting Cosign verification.
  - **Fix:** Lock Python dependencies with `--require-hashes`, align CI Python with `api/Dockerfile`, gate `release.yml` on container smoke + E2E, and add keyless `cosign sign` (`id-token: write`).

- [ ] **M3. Backup Restore Silently Converts HMAC-Signed Outbound Webhooks into Active Unsigned Webhooks**
  - **Files:** `api/app/backup/archive.py` (lines 390, 916–938), `api/app/webhooks.py` (lines 194–200)
  - **Issue:** Export redacts `outbound_webhooks.secret` to `""` while keeping `enabled = True`; restoring the archive causes previously signed webhooks to fire unsigned deliveries immediately.
  - **Fix:** Set `enabled = False` on restored `outbound_webhooks` (and secret-redacted `core_integrations`) when `secret` / `api_key` is empty.

- [ ] **M4. 5 of 8 Advertised Outbound Webhook Events Are Never Emitted**
  - **Files:** `api/app/webhooks.py` (lines 76–85)
  - **Issue:** `payment.succeeded`, `permit.created`, `permit.status_changed`, `complaint.created`, and `agenda.finalized` are selectable in `WEBHOOK_EVENTS` but have no `dispatch_webhook_event(...)` call sites.
  - **Fix:** Wire `dispatch_webhook_event` post-commit in payments, permits, complaints, and agendas (or remove unwired event names).

- [ ] **M5. GL Reconciliation Under-Reports Partial-Then-Patched Bills, Misdates Permit Revenue via `updated_at`, Ignores `permit_fee_entries`, & Swallows DB Errors**
  - **Files:** `api/app/payments/pdf_and_reconciliation.py` (lines 271–385), `api/app/payments/bills.py` (lines 438–445)
  - **Issue:** Patching a partially paid bill to `payment_status = "paid"` leaves `amount_paid` partial so reconciliation under-reports collected revenue; permit reconciliation uses `p.updated_at` as payment date, ignores `permit_fee_entries`, truncates at `LIMIT 2000` / `LIMIT 1000`, and hides SQL errors behind `except Exception: pass`.
  - **Fix:** Reconcile from `bill_transactions` and paid `permit_fee_entries` timestamps with SQL aggregation and explicit error handling.

- [ ] **M6. Unhandled `InvalidToken` in `decrypt_secret` Crashes Public Endpoints and Blocks Admin Secret Overwrite After Key Loss/Mismatch**
  - **Files:** `api/app/crypto.py` (lines 72–78), `api/app/payments/schema.py`, `api/app/integrations.py`, `api/app/sso.py`, `api/app/my_account.py`, `api/app/backup/offsite_and_demo.py`
  - **Issue:** If `SECRETS_ENCRYPTION_KEY` mismatches existing ciphertext, `decrypt_secret` raises `InvalidToken` (`HTTP 500`) even on `GET /api/payments/config`, `GET /api/my-account/summary`, and admin `PUT` endpoints that read existing config before overwriting it.
  - **Fix:** Catch `InvalidToken` in `decrypt_secret` (logging a warning and returning `""` or a recoverable sentinel so admins can re-save secrets).

- [ ] **M7. Multi-Tenant Routing & Isolation Edge Cases (`stripe_webhook`, `get_app_base_url`, `/api/ready`, `origin_csrf_middleware`, & `create_tenant` Rollback)**
  - **Files:** `api/app/payments/stripe_routes.py` (lines 628–636), `api/app/integrations.py` (lines 725–731), `api/app/main.py` (lines 208, 372, 396–413), `api/app/tenancy.py` (lines 360, 387–391)
  - **Issue:**
    1. `stripe_webhook` defaults missing `metadata.tenant_slug` to `"default"` instead of `get_current_tenant_slug()`.
    2. `get_app_base_url()` falls back to global `APP_BASE_URL` for non-default tenants lacking `TENANT_BASE_DOMAIN` / `custom_domain`.
    3. `tenant_middleware` skips `/api/ready`, evaluating non-default tenant sessions against `public.sessions` (`401`).
    4. `origin_csrf_middleware` trusts global `app_host` across all tenant `Host`s in multi-tenant mode.
    5. `create_tenant` cleanup deletes the `platform_tenants` row on bootstrap failure without `DROP SCHEMA IF EXISTS <schema> CASCADE`.
  - **Fix:** Respect resolved tenant context in `stripe_webhook` and `/api/ready`, disable `APP_BASE_URL` / `app_host` cross-tenant fallback when `MULTI_TENANT=true` and `slug != "default"`, and drop partially bootstrapped schemas on rollback.

- [ ] **M8. `gallery` Module Defaults to Disabled on Fresh Installs/Tenants and Maps to `"communications"` in `_PUBLIC_CARD_MODULES`**
  - **Files:** `api/app/registry.py` (lines 92–97, 175, `MODULE_PRESETS`)
  - **Issue:** `"gallery"` is omitted from `_default_enabled_set()` and `MODULE_PRESETS["standard"]`, while `_PUBLIC_CARD_MODULES["gallery"]` checks `"communications"` instead of `"gallery"`.
  - **Fix:** Add `"gallery"` to `_default_enabled_set()` / `MODULE_PRESETS["standard"]` and map `_PUBLIC_CARD_MODULES["gallery"] = "gallery"`.

- [ ] **M9. Utility Tax Roll Certification Permanently Excludes Previously Certified Accounts in Subsequent Years + Statements Ignore Flat Late-Fee Mode**
  - **Files:** `api/app/utilities.py` (lines 397–402, 812–816, 1964–2002, 2089–2126)
  - **Issue:** Tax certification queries require `tax_certified_year IS NULL` and nothing resets `tax_certified_year` when new delinquencies accrue in later years; `calculate_utility_charges` and `generate_utility_bill` also ignore `late_fee_mode == "flat"` when computing `after_due_date_amount`.
  - **Fix:** Allow `(tax_certified_year IS NULL OR tax_certified_year < %s)` (and clear on new billing cycles when balance is paid/re-accrued), and honor `late_fee_mode == "flat"` on statements.

- [ ] **M10. Recreation Program Waitlist Promotion Emails Silently Fail 100% of the Time (`TypeError` on `body_text=`)**
  - **Files:** `api/app/calendar_programs.py` (lines 696–708, 769–781), `api/app/integrations.py` (line 725)
  - **Issue:** Calls `send_direct_email(..., body_text=...)` instead of `body=...`, raising `TypeError` inside `except Exception:` on every waitlist promotion.
  - **Fix:** Change `body_text=` to `body=` at lines 700 and 773.

- [ ] **M11. SSE Streaming Queue `_safe_put` Has No Maximum Wait Deadline (Global AI Stream Semaphore & Thread Starvation)**
  - **Files:** `api/app/ai_assistant/routes.py` (lines 788–869)
  - **Issue:** `_safe_put` loops forever when `q` (maxsize 256) is full and `cancel_ev` is unset; 4 stalled slowloris clients permanently exhaust `_PUBLIC_AI_STREAM_SEM` across the entire server.
  - **Fix:** Enforce a bounded consumer-stall timeout (e.g., 60s) in `_safe_put` that sets `cancel_ev` and aborts `_worker` cleanly.

- [ ] **M12. AI Tool Schema/Route Mismatches in `create_notice`/`update_notice` and `archive_item_to_records`**
  - **Files:** `api/app/ai_assistant/exec_agendas_cms.py` (lines 213–220, 298–303), `api/app/ai_tools_ext/exec_civic.py` (lines 346–384, 696, 723)
  - **Issue:** `create_notice`/`update_notice` persist invalid category `'notice'` instead of `'public_notice'`; `archive_item_to_records` omits item attachments (`repository_files`), uses `DOC-` instead of `REC-`, and returns dead frontend route `"/app/records"` instead of `"/app/records-repo"`.
  - **Fix:** Normalize `'notice'` to `'public_notice'` and share the attachment-archiving helper + `"/app/records-repo"` route with `agendas/item_documents.py`.

- [ ] **M13. Codification Bulk OCR Routes Lack Concurrency Limiters, and PDF Replacements Bypass `mark_companion_stale_if_changed` & Upload Policy**
  - **Files:** `api/app/codification/bulk_import.py` (lines 318–451, 697–820, 888–970), `api/app/codification/bulk_workers.py`, `api/app/notices.py` (lines 482–498), `api/app/agendas/packets_and_comments.py` (lines 345–380), `api/app/agendas/backlog.py` (line 349), `api/app/agendas/council_submissions.py` (lines 249, 319)
  - **Issue:** Codification bulk PDF/URL imports run Tesseract OCR on up to 50 PDFs/request without `_PDF_OCR_SEMAPHORE` / `_TENANT_OCR_LIMITER`; replacing PDFs on code sections, notices, or standalone agendas leaves stale `approved` HTML companions/exemptions active; and code/backlog/submission uploads skip `enforce_pdf_upload_policy`.
  - **Fix:** Gate codification OCR with shared semaphores, call `mark_companion_stale_if_changed` on PDF replacement, and apply `enforce_pdf_upload_policy` consistently.

- [ ] **M14. Protocol-Relative (`//`) Image URL Bypass in Codification Markdown & Missing `X-Requested-With` CSRF Header in `BlogPublicTab` (Masked by Playwright Config)**
  - **Files:** `web/src/modules/codification/codeHelpers.jsx` (lines 20–24), `web/src/modules/codification/SectionEditor.jsx` (line 365), `web/src/modules/blog/BlogPublicTab.jsx` (lines 31–40), `e2e/playwright.config.js` (lines 20–22)
  - **Issue:** `isSafeImageUrl` tests `/^(https?:\/\/|\/)/i`, accepting `//external-host/...`; `BlogPublicTab.jsx`'s `jsonReq` omits `'X-Requested-With': 'fetch'` on authenticated `POST`/`PATCH` calls (failing `origin_csrf_middleware` when `Origin` is absent, which Playwright E2E masked by injecting global `extraHTTPHeaders: { 'X-Requested-With': 'playwright' }`).
  - **Fix:** Use `safeHttpUrl(raw)` from `src/core/safeUrl.js`, route `BlogPublicTab` writes through `api()`, and remove global `X-Requested-With` from `e2e/playwright.config.js` (setting it only in direct API test helpers).

- [ ] **M15. Frontend Navigation, Deep-Link & Error-Boundary Bugs Across Workspace and Public Portals**
  - **Files:** `web/src/core/MyAccountPage.jsx` (lines 319–340, 368–423), `web/src/public/AgendasPublicTab.jsx` (lines 108, 424), `web/src/core/MarkdownMessage.jsx` (lines 16–36), `web/src/modules/codification/CodificationAdminPage.jsx` (lines 135–143), `web/src/home.jsx` (lines 213, 223, 1074), `web/src/portal.jsx` (line 273), `web/src/code.jsx` (line 52)
  - **Issue:**
    1. `MyAccountPage` summary cards call `setTab('permits')` / `setTab('complaints')`, rendering a blank panel instead of calling `onNavigate('my-permits')` / `onNavigate('my-complaints')`.
    2. `AgendasPublicTab` passes `reason` as the first argument (`nextUrl`) to `onRequireAuth`, losing both the auth prompt banner and return path.
    3. `MarkdownMessage` renders `PRM-*` / `CMP-*` staff links as `#/app/...`, which `CoreShell.getWorkspaceRoute()` ignores on `/app/*` paths.
    4. `CodificationAdminPage` looks up numeric `section.id` in `buildSectionMap(chapters)` (which is keyed by lowercase `section_number` strings), breaking `/app/codification-admin/sections/:id` deep links.
    5. `home.jsx` calls unguarded `decodeURIComponent` (crashes on malformed `%` URLs), and `home.jsx`, `portal.jsx`, and `code.jsx` lack top-level `<ErrorBoundary>`.
  - **Fix:** Wire `MyAccountPage` cards to `onNavigate`, pass `('/app', false, reason)` in `AgendasPublicTab`, use `/app/...` SPA navigation in `MarkdownMessage`, match `s.id === targetId` in `CodificationAdminPage`, guard `decodeURIComponent`, and wrap public roots in `<ErrorBoundary>`.

- [ ] **M16. Uncancelled Search-as-You-Type `useEffect` Races Across 10 Views & False `AbortError` Toasts in Streaming AI Assistants**
  - **Files:** `web/src/public/ComplaintsPublicTab.jsx`, `web/src/public/DirectoryAndNoticesPublicTabs.jsx`, `web/src/public/PagesAndFormsPublicTabs.jsx`, `web/src/modules/blog/BlogPublicTab.jsx`, `web/src/modules/complaints/ComplaintsManagePage.jsx`, `web/src/modules/records/RecordsPage.jsx`, `web/src/core/BillingManagePage.jsx`, `web/src/modules/codification/CodificationAdminPage.jsx`, `web/src/core/AuditLogPage.jsx`, `web/src/core/AiAssistantBar.jsx` (lines 211–215), `web/src/core/PublicAiAssistant.jsx` (lines 198–207)
  - **Issue:** 10 search views fire uncancelled fetches on every keystroke without `AbortController`/sequence guards; meanwhile `AiAssistantBar` and `PublicAiAssistant` treat intentional `AbortController.abort()` cancellations as user-visible stream errors.
  - **Fix:** Standardize debounced + abortable search `useEffect` hooks, and return early on `err?.name === 'AbortError' || ctrl.signal.aborted` in AI stream handlers.

- [ ] **M17. WCAG 3.3.2 / 4.1.2 & 1.4.11 Gaps: Required Custom Fields Omit `required`/`aria-required`, and `#cbd5e1` Control Borders (`1.48:1`) Fail Non-Text Contrast**
  - **Files:** `web/src/core/CustomFieldsRenderer.jsx` (lines 64–253), `web/src/modules/permits/FieldInspectorPage.jsx` (lines 163, 696), `web/src/modules/agendas/AgendaMinutesTab.jsx` (line 184), `web/src/core/RichTextEditor.jsx` (line 337), `web/app.css` (line 730)
  - **Issue:** `CustomFieldsRenderer` renders a visual `*` without passing `required` / `aria-required` (or `useId()`-scoped IDs) to inputs; inline `borderColor: '#cbd5e1'` on white backgrounds (`1.48:1`, and `.rte-toolbar` `#829ab1` at `2.91:1`) falls below WCAG 1.4.11's `3.0:1` UI boundary minimum.
  - **Fix:** Pass `required={Boolean(f.required)}` + `useId()` prefixes in `CustomFieldsRenderer.jsx`, and use `#64748b` (`4.76:1`) for interactive control/canvas/toolbar borders.

- [ ] **M18. `PermitDetailWorkspace` Eagerly Pulls 166 KB `MarkdownMessage` Bundle on All Permit Views**
  - **Files:** `web/src/modules/permits/PermitDetailWorkspace.jsx` (line 26), `web/src/core/AiAssistantBar.jsx` (line 23)
  - **Issue:** Static import of `MarkdownMessage` (`react-markdown` + `remark-gfm`, 166 KB minified) forces applicants and staff to download the Markdown parser when opening `MyPermitsPage` or `PermitsReviewPage` even when AI review is disabled.
  - **Fix:** Lazy-load `MarkdownMessage` with `React.lazy` + `<Suspense>` inside `PermitDetailWorkspace.jsx`.

- [ ] **M19. Duplicate/Conflicting Security Headers on Proxied `/api/*` Responses, Trailing-Slash Bypass in `nginx_rate_limits.conf`, & HTTP/1.0 Upstream Subrequests**
  - **Files:** `web/nginx.conf` (lines 52, 82–86, 175–256), `web/nginx.demo.conf` (lines 31, 57–61, 158–186), `web/nginx_rate_limits.conf`, `api/app/main.py` (lines 357–363), `api/Dockerfile` (line 59)
  - **Issue:** Server-level `security_headers.conf` duplicates and conflicts with FastAPI's headers on `/api/*` (sending both `X-Frame-Options: DENY` and `SAMEORIGIN`, plus two `Content-Security-Policy` headers); regexes in `nginx_rate_limits.conf` end with `$` instead of `/?$` (allowing trailing-slash bypass of Nginx rate/body limits); and several proxy blocks omit `proxy_http_version 1.1` while Uvicorn holds `--timeout-keep-alive 300`.
  - **Fix:** Deduplicate `/api/*` security headers (`proxy_hide_header` or scoped includes), use `/?$` in `nginx_rate_limits.conf`, add `proxy_http_version 1.1;` across all proxy blocks, remove dead `proxy_set_header` lines in `location = /`, and lower Uvicorn `--timeout-keep-alive` to `15`.

- [ ] **M20. `backup-offsite.sh` Stages Full Backups in `/tmp` (`tmpfs`), Breaks Restic Deduplication, Blindly Runs `restic init` on Errors, & Ignores `STORAGE_BACKEND`**
  - **Files:** `scripts/backup-offsite.sh` (lines 48, 58–67, 74–103), `scripts/install-vps.sh` (lines 349–354)
  - **Issue:** `mktemp -d` stages full DB + S3/records dumps in `/tmp` (exhausting RAM/tmpfs and changing the backup root path every night so restic cannot match parent snapshots); `if ! restic snapshots; then restic init` runs `init` on transient network/credential errors; `stage_storage_dir` checks `SEAWEEDFS_CID` instead of `STORAGE_BACKEND` (skipping `/data/records` when `STORAGE_BACKEND=local`); and `/var/log/civicdesk/*.log` lacks `logrotate`.
  - **Fix:** Stage in a fixed disk directory (`/var/backups/civicdesk/.stage/${STACK_NAME}` under `flock`), check `restic cat config` + non-empty password before `restic init`, inspect `api`'s `STORAGE_BACKEND`, and add `/etc/logrotate.d/civicdesk`.

- [ ] **M21. Provisioning, Upgrade, Teardown & Demo Script Partial-Failure Hazards**
  - **Files:** `scripts/cloud-init.yaml` (lines 19–33), `scripts/install-vps.sh` (lines 81, 200), `scripts/deploy.sh` (lines 146–168, 216), `scripts/upgrade.sh` (lines 17–41), `scripts/teardown.sh` (line 49), `scripts/demo-reset.sh`, `scripts/demo-snapshot.sh`, `docker-compose.demo.yml` (lines 54, 89)
  - **Issue:** `cloud-init.yaml` requires `INSTALL_SHA256` with no default for its pinned `INSTALL_REF`; `install-vps.sh` omits `python3` from `apt-get install` while `deploy.sh` creates `s3_access_key`/`s3_secret_key` before checking `python3`/`jq` (wedging retries); `upgrade.sh` leaves symlink `request.json` on disk (causing a `systemd.path` crash loop) and truncates `status.json` in-place as root inside a `10001`-owned dir; `teardown.sh --purge` orphans 10 of 11 Swarm secrets; `demo-reset.sh` lacks `flock`; and `demo-snapshot.sh` overwrites `demo_seed.sql` non-atomically while `api` is live.
  - **Fix:** Populate matching `INSTALL_SHA256` in `cloud-init.yaml`, install `python3` in `install-vps.sh` and pre-check `python3`/`jq` before creating S3 secrets, `rm -f` rejected `request.json` and write `status.json` atomically, remove all prefixed Swarm secrets on `--purge`, add `flock` to `demo-reset.sh`, and write temp files + `mv` in `demo-snapshot.sh`.

- [ ] **M22. VPAT / Accessibility Evidence Generator Ignores Pass/Fail Fields & `a11y-site-audit.mjs` Fetches Cross-Origin PDF Links**
  - **Files:** `scripts/generate_a11y_evidence.py` (lines 35–36), `e2e/specs/12-keyboard-focus-a11y.spec.js` (lines 72–99), `e2e/specs/15-pdf-ua-live.spec.js` (lines 50–67), `.github/workflows/ci.yml` (line 143), `e2e/a11y-site-audit.mjs` (lines 81–91, 153), `scripts/validate_pdf_ua_tree.py` (lines 129–133)
  - **Issue:** `generate_a11y_evidence.py` marks criteria `"Supports (automated evidence)"` solely on JSON key presence without checking `missingFocusCount == 0`, `skipLinkActivated == true`, or absence of `"error"`; `a11y-site-audit.mjs --check-pdfs` fetches cross-origin `<a href="*.pdf">` URLs without same-origin filtering; and `validate_pdf_ua_tree.py` does not verify the first heading starts at `H1`.
  - **Fix:** Assert explicit pass predicates in `generate_a11y_evidence.py` and `12-keyboard-focus-a11y.spec.js`, restrict `a11y-site-audit.mjs` PDF fetches to same-origin by default, and check initial heading level in `validate_pdf_ua_tree.py`.

---

## Low Severity & Hardening

- [ ] **L1. DB Connection Pool Env Overrides, 9× N+1 Checkouts in `/api/notifications/pending`, Connection Held During S3 Scan, & `INTRANS` Advisory Lock**
  - **Files:** `api/app/db.py` (lines 48–54), `api/app/notifications.py` (lines 101–108), `api/app/backup/storage_admin.py` (lines 293, 348), `api/app/main.py` (lines 57–72)
  - **Fix:** Support `DB_POOL_MIN_SIZE`/`DB_POOL_MAX_SIZE` env vars; call `get_enabled_module_ids()` once in `get_pending_notifications`; release the DB connection before S3 `list_objects` pagination in `_scan_storage`; and `conn.commit()` immediately after `pg_try_advisory_lock` in `_advisory_lock` (closing `conn` if unlock fails).

- [ ] **L2. Ambient OIDC SSO Grants 10-Minute `require_recent_reauth` Without `prompt=login`, While Auto-Provisioned SSO Admins Lack an OIDC Reauth Flow**
  - **Files:** `api/app/sso.py` (lines 540–543), `api/app/auth.py` (lines 199, 848–878)
  - **Fix:** Only set fresh `reauthenticated_at` when OIDC `auth_time` is recent (or `prompt=login` was requested), and add an OIDC reauth endpoint for SSO-only admin accounts.

- [ ] **L3. Host Upgrade Trigger File Ordering Race (`request.json` Before `status.json`) & Tenant-Admin Upgrade Scope in Self-Hosted Multi-Tenant Mode**
  - **Files:** `api/app/updates.py` (lines 148–163), `api/app/auth.py` (lines 448–453)
  - **Fix:** Write `status.json` atomically before creating/replacing `request.json`, and restrict `require_infra_admin` to default-tenant or platform admin when `MULTI_TENANT=true`.

- [ ] **L4. `LocalStorageClient.list_objects` `.tmp-*` Race, Unregistered Advisory Lock IDs (`88001`/`88002`), Shadowed Backup Router, & `Decimal`->`float` Export**
  - **Files:** `api/app/storage.py` (lines 124–156), `api/app/locks.py`, `api/app/main.py` (lines 75, 92), `api/app/audit.py` (line 45), `api/app/notifications.py` (line 41), `api/app/backup/archive.py` (lines 42, 46, 220)
  - **Fix:** Skip `.tmp-*` and ignore `FileNotFoundError` in `LocalStorageClient.list_objects`; move `88001`/`88002` and `audit`/`notifications` schema bootstrap locks into `AdvisoryLock`; remove duplicate `router` assignment at `archive.py:42`; and serialize `Decimal` without binary float precision loss.

- [ ] **L5. Double HTML-Escaping of `doc_number` in `render_legislative_document_pdf` & Missing `normalize_pdf_text` in `_html_to_pdf_bytes`**
  - **Files:** `api/app/agenda_pdf/packet_and_minutes.py` (lines 696, 705, 743, 749), `api/app/agenda_pdf/doc_renderers.py` (line 213)
  - **Fix:** Escape `heading_line` once at HTML interpolation time, and run `normalize_pdf_text(full_html)` inside `_html_to_pdf_bytes`.

- [ ] **L6. React Compiler ESLint Rules Disabled + Render-Phase Ref Writes & Side-Effect Inside State Updater**
  - **Files:** `web/eslint.config.js`, `web/src/core/AiAssistantBar.jsx` (lines 86–87, 220), `web/src/core/ModalDialog.jsx` (line 34), `web/src/core/CoreShell.jsx` (line 55), `web/src/core/toast.jsx` (line 29), `web/src/modules/agendas/LiveMeetingTab.jsx` (lines 116–127)
  - **Fix:** Enable `eslint-plugin-react-hooks` React Compiler rules (`refs`, `purity`, `immutability`), move ref syncs and `setTimerRunning(false)` out of render/reducer callbacks into `useEffect`, and use lazy `useState(() => Date.now())` initializers.

- [ ] **L7. `useUrlTab` / `BillingManagePage` Embed Sync, Unhandled Clipboard Rejections, Empty Brand Anchor, `role="tabpanel"` Links, & Rollup `manualChunks`**
  - **Files:** `web/src/core/useUrlTab.js`, `web/src/core/BillingManagePage.jsx` (line 62), `web/src/core/UsersPage.jsx` (line 251), `web/src/core/PublicChrome.jsx` (lines 206–225), `web/vite.config.js`
  - **Fix:** Pass parent section key into `BillingManagePage`'s `useUrlTab` and preserve `location.search`; wrap `navigator.clipboard?.writeText` in `try/catch`; render fallback home text or skip empty brand anchor when logo/title are blank; add `aria-controls` / `role="tabpanel"` pairings; and split `vendor-react` / `vendor-markdown` via `manualChunks`.

- [ ] **L8. PostgreSQL `stop_grace_period`, Placeholder `db/init.sql`, `.dockerignore` Hygiene, Dependabot Digest Coverage, `test_backup_schema.py` Regexes, & `test-docker.sh` Isolation**
  - **Files:** `docker-stack.yml` (lines 143–173), `docker-compose.demo.yml` (lines 81–115), `db/init.sql`, `api/.dockerignore`, `web/.dockerignore`, `.github/dependabot.yml`, `tests/test_backup_schema.py` (lines 39–46), `scripts/test-docker.sh`
  - **Fix:** Set `stop_grace_period: 60s` on `db`; remove or populate placeholder `db/init.sql`; exclude `.env*`, `*.key`, `.DS_Store` in `.dockerignore` (and delete `web/.DS_Store`, `web/src/modules/.DS_Store`); make `IF NOT EXISTS` optional in `test_backup_schema.py` regexes; and randomize container/network names + fail on `pg_isready -h 127.0.0.1` timeout in `test-docker.sh`.
