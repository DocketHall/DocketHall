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

- [x] **C1. Multi-Tenant `local_s3` Backups Fail Download (`HTTP 400`) and Are Permanently Deleted by Storage Orphan Purge**
  - **Files:** `api/app/backup/offsite_and_demo.py`, `api/app/backup/storage_admin.py`
  - **Resolved:** Normalized `clean_key` with `strip_tenant_prefix` in `download_offsite_snapshot`, and stripped `tenants/<slug>/` via `_strip_tenant_prefix(key)` before matching `backup_prefix` / `"backups/"` in `_scan_storage` and `delete_storage_object`.

- [x] **C2. Offsite / User-Less Backup Restore (`include_users=False`) Crashes with `ForeignKeyViolation` on `contractor_licenses.user_id` & Skips `source_object_key` Rewriting**
  - **Files:** `api/app/backup/archive.py`, `api/app/backup/storage_admin.py`
  - **Resolved:** Nulled missing `contractor_licenses.user_id` values during `import_archive` when `not has_users`, registered `accessible_html_companions.source_object_key` in `_OBJECT_KEY_COLUMNS` and `object_key_cols`, and added `accessible_html_companions` to `_KEY_REF_SPECS`.

- [x] **C3. Staff Complaints Queue & Mutations Crash with `500 InFailedSqlTransaction` Whenever Any Complaint Has a Linked `code_section_id`**
  - **Files:** `api/app/complaints/helpers.py`
  - **Resolved:** Updated `_batch_fetch_linked_code_sections` and `_fetch_linked_code_section` to query actual `code_sections` / `code_chapters` columns (`section_number`, `title`, `summary`, `code_prefix`) inside `with conn.transaction():` savepoints.

- [x] **C4. All Three Payment Flows in `UtilityBillingWorkspace.jsx` Call Non-Existent or Incompatible Backend Endpoints**
  - **Files:** `web/src/modules/utilities/UtilityBillingWorkspace.jsx`
  - **Resolved:** Updated `/api/payments/public/config` to `/api/payments/config`, `/api/payments/create-checkout-session` to `/api/payments/checkout`, and `amount` to `payment_amount`, and replaced undefined Bootstrap button classes with `app.css` classes (`btn primary`, `btn sm`, `btn`).

- [x] **C5. Nginx `set_real_ip_from 127.0.0.1` & `$trusted_proxy` Never Match Inside Container Bridge Namespace — Global Rate-Limit DoS, Lockout Collapse & `X-Forwarded-Proto: http` Regression**
  - **Files:** `web/05-trusted-proxies.sh`, `web/Dockerfile`, `web/nginx.conf`, `web/nginx.demo.conf`, `docker-stack.yml`, `docker-compose.demo.yml`, `scripts/install-vps.sh`
  - **Resolved:** Added `/docker-entrypoint.d/05-trusted-proxies.sh` to inject strictly validated `WEB_TRUSTED_PROXIES` CIDRs and (only when `TRUST_DOCKER_HOST_GATEWAY=true` behind loopback port binding or `dockethall-firewall.sh` with `PartOf=docker.service`) the exact `/32` or `/128` container host-bridge gateway IP into `/tmp/trusted_proxy_geo.conf` and `/tmp/trusted_real_ip.conf`; kept `TRUST_DOCKER_HOST_GATEWAY=false` by default in `docker-stack.yml`.

- [x] **C6. In-App VPS Upgrade (`install-vps.sh` + `upgrade.sh` + `deploy.sh`) Silently No-Ops Container Updates, Lacks `release-signing-key.asc`, & Misuses Multi-Entry `FETCH_HEAD`**
  - **Files:** `scripts/release-signing-key.asc`, `scripts/install-vps.sh`, `scripts/upgrade.sh`, `scripts/deploy.sh`
  - **Resolved:** Prioritized `CIVICDESK_UPGRADE_COMMIT` unconditionally in `deploy.sh`, persisted `sha-${FULL_COMMIT}` to `upgrade.env` (and any secondary `/etc/civicdesk/stacks/*.env` stacks) after successful deployment in `upgrade.sh`, committed `scripts/release-signing-key.asc` (`968479A1AFF927E37D1A566BB5690EEEBB952194`), and updated `upgrade.sh` to fetch, GPG-verify, and fast-forward merge an explicit `origin/${UPGRADE_BRANCH}` ref instead of `FETCH_HEAD`. *Superseded:* that key was GitHub's web-merge key; it has been replaced by the maintainer release key `F920545F4D322CD95D01A0E766BE10D892319828`.

- [x] **C7. `deploy.sh` Unconditionally Sources `/etc/civicdesk/upgrade.env`, Clobbering `provision-city.sh` Multi-City Variables & Causing `403` CSRF Lockout**
  - **Files:** `scripts/deploy.sh`, `scripts/provision-city.sh`, `scripts/install-vps.sh`
  - **Resolved:** Scoped stack env loading in `deploy.sh` (`/etc/civicdesk/upgrade.env` only for `STACK_NAME=civicdesk`, `/etc/civicdesk/stacks/${STACK_NAME}.env` for secondary stacks) while preserving caller-supplied environment variables over file defaults; prefixed `ADMIN_PW_OUT` with `${CIVICDESK_SECRET_PREFIX}`; persisted per-stack `.env` + loopback firewall rules and collision-free `FRONTEND_SUBNET` probing in `provision-city.sh`.

- [x] **C8. `tests/test_rate_limit_parity.py` Is a Vacuous No-Op Under FastAPI `0.168+`, Masking Unthrottled `100m` Anonymous `POST /api/pdf/public/remediation-requests`**
  - **Files:** `tests/test_rate_limit_parity.py`, `api/app/rate_limit.py`, `web/nginx_rate_limits.conf`
  - **Resolved:** Updated `test_rate_limit_parity.py` to traverse `effective_route_contexts()` + recursive dependency names (asserting `checked_count > 0`), and added rate limits + `128k` body cap for `/api/pdf/public/remediation-requests` and `/api/pdf/public/companions*` in `rate_limit.py` and `nginx_rate_limits.conf`.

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

- [x] **H4. `_validate_permissions` Unpacks Dict Keys `("key", "label")`, Making `complaints.view_private` Unassignable (`HTTP 400`)**
  - **Files:** `api/app/users.py`
  - **Resolved:** Extracted `perm.get("key") if isinstance(perm, dict) else perm[0]` in `_validate_permissions`.

- [x] **H5. Unapproved Draft Meeting Minutes Leaked Publicly via `search_agendas` (Public AI Assistant) and Global Public Search**
  - **Files:** `api/app/ai_assistant/exec_agendas_cms.py`, `api/app/search.py`
  - **Resolved:** Gated `uploaded_minutes_text`, `uploaded_minutes_name`, and `agenda_items.minutes_notes` matching/snippet extraction behind `COALESCE(a.minutes_status, 'draft') = 'approved'` for public and non-`agendas.manage` callers.

- [x] **H6. Public Accessible HTML Companions Leak Embargoed/Expired Notices & Unpublished Code Chapters, Plus Cross-Module RBAC & Empty-Body QA Checklist Bypass**
  - **Files:** `api/app/pdf_companions.py`
  - **Resolved:** Aligned `_is_parent_publicly_visible` with `publish_at <= now()`, `expires_at >= CURRENT_DATE`, recursive ancestor/chapter `is_published`, and `is_public_card_enabled(...)`; enforced per-`source_type` permissions via `_require_companion_permission`; and made `CompanionApproveIn` body required on `approve_companion`.

- [x] **H7. Confidential Complainant Two-Way Messages Exposed Unauthenticated via `/api/complaints/public-lookup`**
  - **Files:** `api/app/complaints/public.py`
  - **Resolved:** Returned `messages=[]` and redacted `action == 'message'` activity notes on unauthenticated `public_complaint_lookup`.

- [x] **H8. Internal Staff Permit Review/Routing Notes Leaked to Applicants in Permit PDFs & Workflow Steps, and Staff Contractor Notes Leaked via `/api/permits/contractors/mine`**
  - **Files:** `api/app/permits/documents.py`, `api/app/permits/helpers.py`, `api/app/permits/imports_and_contractors.py`
  - **Resolved:** Passed `include_internal=has_permission(user, "permits.manage")` in `get_permit_pdf`, redacted `permit_workflow_steps.notes` when `not include_internal`, and stripped staff `notes` from `/contractors/mine*` responses for non-managers.

- [x] **H9. Agenda Minutes PDF S3 Cache Key Hashes Non-Existent Item Keys, Serving Stale Pre-Meeting Minutes PDFs**
  - **Files:** `api/app/agendas/packets_and_comments.py`
  - **Resolved:** Hashed actual `_load_agenda` item keys (`minutes_action`, `minutes_motion_by`, `minutes_second_by`, `minutes_vote`, `minutes_notes`, `minutes_roll_call`, `ordinance_number`) in `_agenda_pdf_cache_key`.

- [x] **H10. Extended AI Tool `update_todo` Deterministically Crashes with `UnboundLocalError`**
  - **Files:** `api/app/ai_tools_ext/exec_civic.py`
  - **Resolved:** Removed the undefined `_touch_agenda(conn, ag_id)` call from the `update_todo` branch.

- [x] **H11. Cross-User Offline Draft Contamination & Auto-Sync Leak on Shared Devices in Field Inspector Mode**
  - **Files:** `web/src/modules/permits/FieldInspectorPage.jsx`, `web/src/public/AuthModal.jsx`, `web/src/core/api.js`
  - **Resolved:** Scoped inspector `localStorage` keys by `<host>_<user.id>`, tagged drafts with `owner_user_id` checked prior to auto-sync, cleared all `dockethall_inspector_*` keys in `clearClientSessionCaches()`, and invoked `clearClientSessionCaches()` on login/register/demo-login in `AuthModal.jsx`.

- [x] **H12. Field Inspector Offline Photo Drafts Silently Overflow 5 MB `localStorage` Quota and Report False Success**
  - **Files:** `web/src/modules/permits/FieldInspectorPage.jsx`
  - **Resolved:** Downscaled/compressed captured camera photos on an offscreen `<canvas>` (max 1600px JPEG 0.8), returned a boolean from `writeJsonStorage` so quota overflow triggers an explicit error toast instead of a false success toast, and added a `syncingRef` re-entrancy lock to `syncAllDrafts`.

- [x] **H13. Six `<ModalDialog>` Overlays Reference Undefined `.modal-backdrop` and `.modal-card` CSS Classes**
  - **Files:** `web/app.css`
  - **Resolved:** Defined `.modal-backdrop` (`position: fixed; inset: 0; z-index: 1000; ...`) and `.modal-card` in `web/app.css`.

- [x] **H14. Concurrent `attachDialogA11y` Capture Listeners & Docked `AiAssistantBar` `aria-modal="true"` Cause Focus Deadlocks, Dual-Escape Close, and Focus Restoration Loss (WCAG 2.1.2 / 2.4.3)**
  - **Files:** `web/src/core/a11y.js`, `web/src/core/AiAssistantBar.jsx`, `web/src/core/PublicAiAssistant.jsx`
  - **Resolved:** Added a module-level `_dialogStack` in `a11y.js` so only the topmost dialog traps `Tab` and `Escape` (`stopImmediatePropagation`), converted floating `AiAssistantBar` to a non-modal `role="region"` with `Escape`-to-minimize focus restoration, and restored focus explicitly to `launcherBtnRef` on `PublicAiAssistant` close.

- [x] **H15. "Skip to Main Content" Links on `/portal` and `/code` Are Non-Functional (WCAG 2.4.1)**
  - **Files:** `web/src/portal.jsx`, `web/src/code.jsx`
  - **Resolved:** Added `tabIndex={-1}` to `<main id="portal-main">` and `<main id="code-main">`.

- [x] **H16. Service Worker (`sw.js`) Offline Crash on `/app/field-inspector` & Nginx `Permissions-Policy: geolocation=()` Breaking "Pin My GPS Location"**
  - **Files:** `web/public/sw.js`, `web/security_headers.conf`, `web/security_headers.demo.conf`, `web/src/public/ComplaintsPublicTab.jsx`
  - **Resolved:** Returned a valid `503` fallback `Response` in `sw.js` when offline and uncached, updated `Permissions-Policy` to `geolocation=(self)`, and added geolocation error callbacks to both GPS buttons in `ComplaintsPublicTab.jsx`.

- [x] **H17. Nginx `proxy_buffering on` Into RAM-Backed `/var/cache/nginx` (`tmpfs`) Causes `web` Container OOM-Kill on Large Downloads + 60s Snapshot Timeout**
  - **Files:** `web/nginx.conf`, `web/nginx.demo.conf`, `web/nginx_rate_limits.conf`
  - **Resolved:** Set `proxy_max_temp_file_size 0;` globally in `nginx.conf` and `nginx.demo.conf`, set `proxy_buffering off;` on `/api/backup/export`, and added a dedicated `location = /api/backup/snapshots/download` with `proxy_buffering off;` and `300s` timeouts.

- [x] **H18. `dockethall-firewall.service` Lacks `PartOf=docker.service` & `security_guard.py` Missed Synchronous DB I/O Blocking `async def tenant_middleware`**
  - **Files:** `scripts/install-vps.sh`, `api/app/main.py`, `scripts/security_guard.py`
  - **Resolved:** Added `PartOf=docker.service` to `dockethall-firewall.service` (in C5), offloaded `tenancy.resolve_tenant_for_request` and `observability.send_error_alert` via `run_in_threadpool` in `main.py`, and updated `security_guard.py` Rule 12 and Rule 18 (`APIRouter(prefix=...)` tracking).

---

## Medium Severity — Logic, Accounting, Multi-Tenancy, UX/A11y, Supply-Chain & Ops

- [x] **M1. Core Admin UI Chunks (`UsersPage`, `IntegrationsPage`, `BackupRestorePage`, etc.) Fall Outside Nginx `/assets/app/` Auth Guard**
  - **Files:** `web/vite.config.js`, `web/nginx.conf`, `web/nginx.demo.conf`
  - **Resolved:** Included `/src/core/` in `hasInternalModule` (`vite.config.js`) so non-public admin chunks emit under `assets/app/`, changed `/assets/app/` `Cache-Control` to `"private, no-store"`, and removed dead `/app.css` and `/js/` Nginx blocks.

- [x] **M2. Supply-Chain & Release Pipeline Gaps: Unhashed Python Deps, Unsigned GHCR Images, Python 3.12 vs 3.15 Mismatch, & Skipped Release E2E Gates**
  - **Files:** `.github/workflows/ci.yml`, `.github/workflows/release.yml`
  - **Resolved:** Aligned CI and release Python version to `"3.15"`, pinned `weasyprint` and `pypdf` ranges in `ci.yml`, added `api`+`web` container boot `/api/health` smoke test in `release.yml`, and added `id-token: write` + keyless `cosign sign --yes` by digest.

- [x] **M3. Backup Restore Silently Converts HMAC-Signed Outbound Webhooks into Active Unsigned Webhooks**
  - **Files:** `api/app/backup/archive.py`
  - **Resolved:** Disabled restored `outbound_webhooks` and secret-bearing `core_integrations` rows whose secrets were redacted to `""` during export.

- [x] **M4. 5 of 8 Advertised Outbound Webhook Events Are Never Emitted**
  - **Files:** `api/app/payments/stripe_routes.py`, `api/app/complaints/helpers.py`, `api/app/agendas/routes.py`, `api/app/permits/routes.py`
  - **Resolved:** Wired post-commit `dispatch_webhook_event(...)` calls for `payment.succeeded`, `complaint.created`, `agenda.finalized`, `permit.created`, and `permit.status_changed`.

- [x] **M5. GL Reconciliation Under-Reports Partial-Then-Patched Bills, Misdates Permit Revenue via `updated_at`, Ignores `permit_fee_entries`, & Swallows DB Errors**
  - **Files:** `api/app/payments/pdf_and_reconciliation.py`
  - **Resolved:** Aggregated `permit_fee_entries` payments/refunds and `paid_at` timestamps in `_query_reconciliation_rows`, removed the silent `except Exception: pass`, and corrected `get_gl_reconciliation` so `paid` bills with partial prior `amount_paid` reconcile full `billed_c`.

- [x] **M6. Unhandled `InvalidToken` in `decrypt_secret` Crashes Public Endpoints and Blocks Admin Secret Overwrite After Key Loss/Mismatch**
  - **Files:** `api/app/crypto.py`
  - **Resolved:** Caught `InvalidToken` in `decrypt_secret`, logging a warning and returning `""` so public endpoints don't `500` and admins can overwrite stale/rotated secrets.

- [x] **M7. Multi-Tenant Routing & Isolation Edge Cases (`stripe_webhook`, `get_app_base_url`, `/api/ready`, `origin_csrf_middleware`, & `create_tenant` Rollback)**
  - **Files:** `api/app/payments/stripe_routes.py`, `api/app/integrations.py`, `api/app/main.py`, `api/app/tenancy.py`
  - **Resolved:** Fallback to `get_current_tenant_slug()` in `stripe_webhook`, return `""` instead of `APP_BASE_URL` for non-default multi-tenant `get_app_base_url`, route `/api/ready` through `tenant_middleware`, restrict multi-tenant `origin_csrf_middleware` to `{req_host}`, and `DROP SCHEMA IF EXISTS ... CASCADE` on `create_tenant` bootstrap failure.

- [x] **M8. `gallery` Module Defaults to Disabled on Fresh Installs/Tenants and Maps to `"communications"` in `_PUBLIC_CARD_MODULES`**
  - **Files:** `api/app/registry.py`
  - **Resolved:** Added `gallery` to `_default_enabled_set()` and mapped `_PUBLIC_CARD_MODULES["gallery"] = "gallery"`.

- [x] **M9. Utility Tax Roll Certification Permanently Excludes Previously Certified Accounts in Subsequent Years + Statements Ignore Flat Late-Fee Mode**
  - **Files:** `api/app/utilities.py`
  - **Resolved:** Changed tax certification eligibility to `(tax_certified_year IS NULL OR tax_certified_year < %s)` and honored `late_fee_mode == "flat"` in `calculate_utility_charges` and `generate_utility_bill`.

- [x] **M10. Recreation Program Waitlist Promotion Emails Silently Fail 100% of the Time (`TypeError` on `body_text=`)**
  - **Files:** `api/app/calendar_programs.py`
  - **Resolved:** Replaced `body_text=` with `body=` and added `link_path="/#calendar"` in both waitlist promotion email calls.

- [x] **M11. SSE Streaming Queue `_safe_put` Has No Maximum Wait Deadline (Global AI Stream Semaphore & Thread Starvation)**
  - **Files:** `api/app/ai_assistant/routes.py`
  - **Resolved:** Added a 60-second consumer-stall deadline in `_safe_put` that sets `cancel_ev` and aborts `_worker` cleanly.

- [x] **M12. AI Tool Schema/Route Mismatches in `create_notice`/`update_notice` and `archive_item_to_records`**
  - **Files:** `api/app/ai_assistant/exec_agendas_cms.py`, `api/app/ai_tools_ext/exec_civic.py`
  - **Resolved:** Normalized `'notice'` to `'public_notice'` in `create_notice`/`update_notice`, used `REC-` doc numbers in `archive_item_to_records`, and updated returned routes to `"/app/records-repo"`.

- [x] **M13. Codification Bulk OCR Routes Lack Concurrency Limiters, and PDF Replacements Bypass `mark_companion_stale_if_changed` & Upload Policy**
  - **Files:** `api/app/codification_parser/ocr_and_clean.py`, `api/app/codification/bulk_import.py`, `api/app/notices.py`, `api/app/agendas/packets_and_comments.py`, `api/app/agendas/backlog.py`, `api/app/agendas/council_submissions.py`
  - **Resolved:** Gated `_ocr_single_image` behind `_TENANT_OCR_LIMITER` + `_PDF_OCR_SEMAPHORE`, added `mark_companion_stale_if_changed` on section/notice/standalone-agenda PDF replacements, and added `enforce_pdf_upload_policy` to section, backlog, and council submission PDF uploads.

- [x] **M14. Protocol-Relative (`//`) Image URL Bypass in Codification Markdown & Missing `X-Requested-With` CSRF Header in `BlogPublicTab` (Masked by Playwright Config)**
  - **Files:** `web/src/modules/codification/codeHelpers.jsx`, `web/src/modules/codification/SectionEditor.jsx`, `web/src/modules/blog/BlogPublicTab.jsx`, `e2e/playwright.config.js`
  - **Resolved:** Replaced regex image URL checks with `safeHttpUrl(...)` in `codeHelpers.jsx` and `SectionEditor.jsx`, added `'X-Requested-With': 'fetch'` in `BlogPublicTab.jsx`, and removed global `extraHTTPHeaders` from `e2e/playwright.config.js`.

- [x] **M15. Frontend Navigation, Deep-Link & Error-Boundary Bugs Across Workspace and Public Portals**
  - **Files:** `web/src/core/MyAccountPage.jsx`, `web/src/public/AgendasPublicTab.jsx`, `web/src/core/MarkdownMessage.jsx`, `web/src/modules/codification/CodificationAdminPage.jsx`, `web/src/home.jsx`, `web/src/portal.jsx`, `web/src/code.jsx`
  - **Resolved:** Wired `MyAccountPage` summary cards to `onNavigate('my-permits')` / `onNavigate('my-complaints')`, passed `('/app', false, reason)` in `AgendasPublicTab`, updated `MarkdownMessage` staff links to `/app/...`, searched flattened sections by `s.id === targetId` in `CodificationAdminPage`, guarded `decodeURIComponent` in `home.jsx`, and wrapped `home.jsx`, `portal.jsx`, and `code.jsx` roots in `<ErrorBoundary>`.

- [x] **M16. Uncancelled Search-as-You-Type `useEffect` Races Across 10 Views & False `AbortError` Toasts in Streaming AI Assistants**
  - **Files:** `web/src/public/ComplaintsPublicTab.jsx`, `web/src/public/DirectoryAndNoticesPublicTabs.jsx`, `web/src/public/PagesAndFormsPublicTabs.jsx`, `web/src/modules/blog/BlogPublicTab.jsx`, `web/src/modules/complaints/ComplaintsManagePage.jsx`, `web/src/modules/records/RecordsPage.jsx`, `web/src/core/BillingManagePage.jsx`, `web/src/modules/codification/CodificationAdminPage.jsx`, `web/src/core/AuditLogPage.jsx`, `web/src/core/AiAssistantBar.jsx`, `web/src/core/PublicAiAssistant.jsx`
  - **Resolved:** Added `AbortController` / request-sequence guards + 150ms debouncing across all search-driven `useEffect` hooks, and ignored intentional `AbortError` cancellations in `AiAssistantBar.jsx` and `PublicAiAssistant.jsx`.

- [x] **M17. WCAG 3.3.2 / 4.1.2 & 1.4.11 Gaps: Required Custom Fields Omit `required`/`aria-required`, and `#cbd5e1` Control Borders (`1.48:1`) Fail Non-Text Contrast**
  - **Files:** `web/src/core/CustomFieldsRenderer.jsx`, `web/src/modules/permits/FieldInspectorPage.jsx`, `web/src/modules/agendas/AgendaMinutesTab.jsx`, `web/src/core/RichTextEditor.jsx`
  - **Resolved:** Added `required` + `aria-required` + `useId()` prefixes in `CustomFieldsRenderer.jsx`, and darkened interactive button/canvas/color-input borders from `#cbd5e1` to `#64748b`.

- [x] **M18. `PermitDetailWorkspace` Eagerly Pulls 166 KB `MarkdownMessage` Bundle on All Permit Views**
  - **Files:** `web/src/modules/permits/PermitDetailWorkspace.jsx`
  - **Resolved:** Lazy-loaded `MarkdownMessage` via `React.lazy` + `<Suspense>` inside `PermitDetailWorkspace.jsx`.

- [x] **M19. Duplicate/Conflicting Security Headers on Proxied `/api/*` Responses, Trailing-Slash Bypass in `nginx_rate_limits.conf`, & HTTP/1.0 Upstream Subrequests**
  - **Files:** `web/nginx.conf`, `web/nginx.demo.conf`, `web/nginx_rate_limits.conf`, `api/Dockerfile`
  - **Resolved:** Scoped `security_headers.conf` to static/HTML locations so FastAPI owns `/api/*` security headers without duplication/conflicts, removed dead `proxy_set_header` lines in static location blocks, updated `nginx_rate_limits.conf` patterns to `/?$` with `proxy_http_version 1.1;`, added `proxy_http_version 1.1;` to `/_auth` and `/api/ready`, and lowered Uvicorn `--timeout-keep-alive` to `15`.

- [x] **M20. `backup-offsite.sh` Stages Full Backups in `/tmp` (`tmpfs`), Breaks Restic Deduplication, Blindly Runs `restic init` on Errors, & Ignores `STORAGE_BACKEND`**
  - **Files:** `scripts/backup-offsite.sh`, `scripts/install-vps.sh`
  - **Resolved:** Staged restic backups in deterministic `/var/backups/civicdesk/.stage/${STACK_NAME}` under `flock`, required `RESTIC_PASSWORD`/`RESTIC_PASSWORD_FILE` and checked `restic cat config` before `restic init`, inspected `api`'s `STORAGE_BACKEND` env var in `stage_storage_dir`, and added `/etc/logrotate.d/civicdesk`.

- [x] **M21. Provisioning, Upgrade, Teardown & Demo Script Partial-Failure Hazards**
  - **Files:** `scripts/install-vps.sh`, `scripts/deploy.sh`, `scripts/upgrade.sh`, `scripts/teardown.sh`, `scripts/demo-reset.sh`, `scripts/demo-snapshot.sh`
  - **Resolved:** Installed `python3` and `jq` in `install-vps.sh`, pre-checked `python3`/`jq` before creating S3 secrets and removed redundant host `npm run build` in `deploy.sh`, unlinked rejected `request.json` symlinks and wrote `status.json` atomically in `upgrade.sh`, removed all 11 prefixed Swarm secrets on `teardown.sh --purge`, added `flock` to `demo-reset.sh`, and made `demo-snapshot.sh` write atomically via `.tmp` + `mv -f`.

- [x] **M22. VPAT / Accessibility Evidence Generator Ignores Pass/Fail Fields & `a11y-site-audit.mjs` Fetches Cross-Origin PDF Links**
  - **Files:** `scripts/generate_a11y_evidence.py`, `e2e/specs/12-keyboard-focus-a11y.spec.js`, `e2e/a11y-site-audit.mjs`, `scripts/validate_pdf_ua_tree.py`
  - **Resolved:** Enforced explicit pass predicates in `generate_a11y_evidence.py` and `12-keyboard-focus-a11y.spec.js` (`missingFocusIndicators == []`), restricted `a11y-site-audit.mjs --check-pdfs` to same-origin links, and checked initial `H1` heading level in `validate_pdf_ua_tree.py`.

---

## Low Severity & Hardening

- [x] **L1. DB Connection Pool Env Overrides, 9× N+1 Checkouts in `/api/notifications/pending`, Connection Held During S3 Scan, & `INTRANS` Advisory Lock**
  - **Files:** `api/app/db.py` (lines 48–54), `api/app/notifications.py` (lines 101–108), `api/app/backup/storage_admin.py` (lines 293, 348), `api/app/main.py` (lines 57–72)
  - **Fix:** Support `DB_POOL_MIN_SIZE`/`DB_POOL_MAX_SIZE` env vars; call `get_enabled_module_ids()` once in `get_pending_notifications`; release the DB connection before S3 `list_objects` pagination in `_scan_storage`; and `conn.commit()` immediately after `pg_try_advisory_lock` in `_advisory_lock` (closing `conn` if unlock fails).

- [x] **L2. Ambient OIDC SSO Grants 10-Minute `require_recent_reauth` Without `prompt=login`, While Auto-Provisioned SSO Admins Lack an OIDC Reauth Flow**
  - **Files:** `api/app/sso.py` (lines 540–543), `api/app/auth.py` (lines 199, 848–878)
  - **Fix:** Only set fresh `reauthenticated_at` when OIDC `auth_time` is recent (or `prompt=login` was requested), and add an OIDC reauth endpoint for SSO-only admin accounts.

- [x] **L3. Host Upgrade Trigger File Ordering Race (`request.json` Before `status.json`) & Tenant-Admin Upgrade Scope in Self-Hosted Multi-Tenant Mode**
  - **Files:** `api/app/updates.py` (lines 148–163), `api/app/auth.py` (lines 448–453)
  - **Fix:** Write `status.json` atomically before creating/replacing `request.json`, and restrict `require_infra_admin` to default-tenant or platform admin when `MULTI_TENANT=true`.

- [x] **L4. `LocalStorageClient.list_objects` `.tmp-*` Race, Unregistered Advisory Lock IDs (`88001`/`88002`), Shadowed Backup Router, & `Decimal`->`float` Export**
  - **Files:** `api/app/storage.py` (lines 124–156), `api/app/locks.py`, `api/app/main.py` (lines 75, 92), `api/app/audit.py` (line 45), `api/app/notifications.py` (line 41), `api/app/backup/archive.py` (lines 42, 46, 220)
  - **Fix:** Skip `.tmp-*` and ignore `FileNotFoundError` in `LocalStorageClient.list_objects`; move `88001`/`88002` and `audit`/`notifications` schema bootstrap locks into `AdvisoryLock`; remove duplicate `router` assignment at `archive.py:42`; and serialize `Decimal` without binary float precision loss.

- [x] **L5. Double HTML-Escaping of `doc_number` in `render_legislative_document_pdf` & Missing `normalize_pdf_text` in `_html_to_pdf_bytes`**
  - **Files:** `api/app/agenda_pdf/packet_and_minutes.py` (lines 696, 705, 743, 749), `api/app/agenda_pdf/doc_renderers.py` (line 213)
  - **Fix:** Escape `heading_line` once at HTML interpolation time, and run `normalize_pdf_text(full_html)` inside `_html_to_pdf_bytes`.

- [x] **L6. React Compiler ESLint Rules Disabled + Render-Phase Ref Writes & Side-Effect Inside State Updater**
  - **Files:** `web/eslint.config.js`, `web/src/core/AiAssistantBar.jsx` (lines 86–87, 220), `web/src/core/ModalDialog.jsx` (line 34), `web/src/core/CoreShell.jsx` (line 55), `web/src/core/toast.jsx` (line 29), `web/src/modules/agendas/LiveMeetingTab.jsx` (lines 116–127)
  - **Fix:** Enable `eslint-plugin-react-hooks` React Compiler rules (`refs`, `purity`, `immutability`), move ref syncs and `setTimerRunning(false)` out of render/reducer callbacks into `useEffect`, and use lazy `useState(() => Date.now())` initializers.

- [x] **L7. `useUrlTab` / `BillingManagePage` Embed Sync, Unhandled Clipboard Rejections, Empty Brand Anchor, `role="tabpanel"` Links, & Rollup `manualChunks`**
  - **Files:** `web/src/core/useUrlTab.js`, `web/src/core/BillingManagePage.jsx` (line 62), `web/src/core/UsersPage.jsx` (line 251), `web/src/core/PublicChrome.jsx` (lines 206–225), `web/vite.config.js`
  - **Fix:** Pass parent section key into `BillingManagePage`'s `useUrlTab` and preserve `location.search`; wrap `navigator.clipboard?.writeText` in `try/catch`; render fallback home text or skip empty brand anchor when logo/title are blank; add `aria-controls` / `role="tabpanel"` pairings; and split `vendor-react` / `vendor-markdown` via `manualChunks`.

- [x] **L8. PostgreSQL `stop_grace_period`, Placeholder `db/init.sql`, `.dockerignore` Hygiene, Dependabot Digest Coverage, `test_backup_schema.py` Regexes, & `test-docker.sh` Isolation**
  - **Files:** `docker-stack.yml` (lines 143–173), `docker-compose.demo.yml` (lines 81–115), `db/init.sql`, `api/.dockerignore`, `web/.dockerignore`, `.github/dependabot.yml`, `tests/test_backup_schema.py` (lines 39–46), `scripts/test-docker.sh`
  - **Fix:** Set `stop_grace_period: 60s` on `db`; remove or populate placeholder `db/init.sql`; exclude `.env*`, `*.key`, `.DS_Store` in `.dockerignore` (and delete `web/.DS_Store`, `web/src/modules/.DS_Store`); make `IF NOT EXISTS` optional in `test_backup_schema.py` regexes; and randomize container/network names + fail on `pg_isready -h 127.0.0.1` timeout in `test-docker.sh`.
