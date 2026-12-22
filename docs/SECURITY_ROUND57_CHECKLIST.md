# DocketHall Security & Hardening Checklist (Round 57)

Tracking all findings from the 2026-12-14 security and hardening review.

## High Severity
- [x] **H1. Stripe Checkout Session Replay on Re-opened / Newly Assessed Fees** (`api/app/payments/stripe_routes.py`, `api/app/payments/schema.py`, `api/app/backup/archive.py`)
  - Added `stripe_processed_sessions` table (and registered it in `archive.py` backup tables); `_mark_item_paid()` atomically claims `session_id` via `_claim_stripe_session()` and rejects reused `session_id`s with HTTP `409`.
- [x] **H2. Fail-Closed GPG Verification & Key Import in `install-vps.sh` / `upgrade.sh`** (`scripts/install-vps.sh`, `scripts/upgrade.sh`)
  - Removed silent `|| true` on GPG key import, warned if no signing key is configured when `CIVICDESK_VERIFY_GIT_SIG=true`, and added a fail-closed keyring check in `upgrade.sh` before `git verify-commit FETCH_HEAD`. *Superseded:* the bundled key was GitHub's own; the scripts now accept only the maintainer release key, by exact fingerprint (see [RELEASE_PROCESS.md](RELEASE_PROCESS.md)).
- [x] **H3. Unverified `curl | sh` Docker Install & Mutable `cloud-init.yaml` Script Fetch** (`scripts/install-vps.sh`, `scripts/cloud-init.yaml`)
  - Replaced `curl -fsSL https://get.docker.com | sh` with Docker's signed `apt` repository + GPG key; updated `cloud-init.yaml` to require a pinned `INSTALL_REF` commit and its `INSTALL_SHA256` before execution.
- [x] **H4. Unencrypted Off-Site Backups & Missing Cleanup Trap** (`scripts/backup-offsite.sh`)
  - Added an `EXIT` cleanup trap for incomplete snapshot directories and required `RESTIC_REPOSITORY` or `BACKUP_GPG_PASSPHRASE` (symmetric AES-256 GPG) before `rclone copy` unless `ALLOW_UNENCRYPTED_OFFSITE=true`.
- [x] **H5. Host-Mode Port `8080` Exposure Warning in `deploy.sh` & Swarm Stack** (`scripts/deploy.sh`, `docker-stack.yml`)
  - Added an explicit Linux host-firewall warning in `deploy.sh` when `/usr/local/sbin/dockethall-firewall.sh` is absent (Swarm `mode: host` is retained for local macOS Colima/Docker Desktop compatibility).

## Medium Severity
- [x] **M1. `require_recent_reauth` Rejects `ps.` Platform Support Tokens** (`api/app/auth.py`)
  - Verified `ps.` token via `_verify_platform_token(token)` and derived `issued_at = int(parts[2]) - int(SESSION_TTL.total_seconds())`.
- [x] **M2. Overly Broad Default `TRUSTED_PROXIES` (RFC1918) Enabling `X-Forwarded-For` Spoofing** (`api/app/rate_limit.py`, `docker-stack.yml`, `docker-compose.demo.yml`)
  - Restricted `_TRUSTED_DEFAULT_NETS` to loopback (`127.0.0.0/8`, `::1/128`) and configured `TRUSTED_PROXIES` explicitly in `docker-stack.yml` and `docker-compose.demo.yml`.
- [x] **M3. Indirect Prompt Injection via Untrusted Document & External Content** (`api/app/ai_assistant/routes.py`, `api/app/ai_assistant/exec_ops_permits.py`, `api/app/ai_assistant/exec_search_records.py`, `api/app/external_search.py`)
  - Wrapped extracted permit, record, and external search text in `<untrusted_document_content>...</untrusted_document_content>` (escaping closing tags) and added an explicit `UNTRUSTED DATA RULE` to `sys_instruction`.
- [x] **M4. Unbounded PDF Page Count in Remediation & HTML Conversion (CPU/Memory DoS)** (`api/app/pdf_remediate.py`, `api/app/codification_parser/ocr_and_clean.py`)
  - Enforced a 500-page limit in `remediate_pdf_bytes` and `pdf_to_accessible_html`, and a 1000-page limit in `extract_pdf_document`.
- [x] **M5. Missing Defensive HTTP Security Headers on Direct API Responses** (`api/app/main.py`)
  - Added `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (for non-HTML responses), and `Strict-Transport-Security` (when `COOKIE_SECURE=True`).
- [x] **M6. Demo Compose Resource Limits & `--proxy-headers`, Stale Pre-Pull Tags, UFW Default Policy, & Upgrade Trigger Validation** (`docker-compose.demo.yml`, `scripts/install-vps.sh`, `scripts/upgrade.sh`)
  - Added `deploy.resources.limits` and `--proxy-headers` to `docker-compose.demo.yml`; aligned `install-vps.sh` pre-pull tags (`python:3.13-slim`, `nginxinc/nginx-unprivileged:1.31-alpine`); set `ufw default deny incoming` / `allow outgoing`; rejected symlink `request.json` in `upgrade.sh`.

## Low Severity & Hardening
- [x] **L1. Session Revocation on `enable_totp` & TOTP Oracle Prevention** (`api/app/auth.py`)
  - Revoked other active sessions on `enable_totp` and recorded failed login attempts before returning `X-TOTP-Required: true` when `totp_code` is empty.
- [x] **L2. Stronger Password Policy (`password != username`)** (`api/app/auth.py`)
  - Disallowed `password == username` in `/api/register` and `/api/change-password`.
- [x] **L3. Atomic Shared Rate Limiting & Tenant-Scoped Rate-Limit Keys** (`api/app/rate_limit.py`, `api/app/main.py`)
  - Added `pg_advisory_xact_lock(hashtext(...))` in `_check_shared` and scoped middleware rate-limit keys by `tenant_slug`.
- [x] **L4. AI Daily Spend Limit Reservation Against Concurrent Races** (`api/app/ai_assistant/providers.py`)
  - Added `_reserve_daily_budget()` with `_BUDGET_LOCK` and `_INFLIGHT_RESERVED_USD` around `_call_gemini` and `_stream_gemini_or_meta`.
- [x] **L5. CSV Formula Injection Edge Cases (`\n` and Leading Spaces)** (`api/app/csv_utils.py`)
  - Normalized leading whitespace (`lstrip(" \t\r\n")`) and checked `\n` before prefixing `'` (preserving negative numeric literals).
- [x] **L6. Backup JSON Structure Validation & Upload Magic-Byte Verification** (`api/app/backup/archive.py`, `api/app/storage.py`)
  - Validated `isinstance(manifest, dict)` and `isinstance(rows, list)` (with `dict` elements) in `import_archive()`; verified `.zip`/`.doc`/`.xls` magic-byte checks are present in `storage.py`.
- [x] **L7. Frontend Logout Cleanup (`dockethall_inspector_drafts_v1` + SW Cache) & `MarkdownMessage` `<img>` Guard** (`web/src/core/CoreShell.jsx`, `web/src/core/MarkdownMessage.jsx`)
  - Cleared the inspection queue and parcel copies, the older `dockethall_inspector_drafts_v1` drafts, and the `dockethall-shell-v1` cache on sign-out. Unsent inspection drafts and photos in the current format (including signatures) are **not** cleared automatically, because they exist nowhere else: sign-out warns about them and offers to keep or delete them, a session that expires keeps them, and `web/src/core/fieldWork.js` deletes work left by other users after 30 days. Also added an `img` component override in `MarkdownMessage.jsx` using `normalizeSafeHref`.
- [x] **L8. Nginx Dotfile Block** (`web/nginx.conf`, `web/nginx.demo.conf`)
  - Added `location ~ /\.(?!well-known) { return 404; }` to both Nginx configs.
- [x] **L9. `docker-stack.yml` Healthchecks, `deploy.sh` Cleanup, `provision-city.sh` Validation, & `security_guard.py` Coverage** (`docker-stack.yml`, `scripts/deploy.sh`, `scripts/provision-city.sh`, `scripts/security_guard.py`)
  - Added `healthcheck` for `web` and `seaweedfs` in `docker-stack.yml`; removed dead `SESSION_SECRET` code in `deploy.sh`; validated `STACK_NAME` and `CIVICDESK_PORT` in `provision-city.sh`; added `os.system`, `os.popen`, `marshal.loads`, and unsafe `yaml.load` checks in `security_guard.py`.
