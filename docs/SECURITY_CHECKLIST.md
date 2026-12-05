# DocketHall Security Remediation Checklist

Tracking all findings from the 2026-12-04 full-application security review.

## High Severity
- [x] **H1. Cross-Tenant Payment Verification Bypass & Stripe Path Injection** (`api/app/payments.py`)
  - Validated `session_id` format (`^cs_(test|live)_[A-Za-z0-9_]+$`) and encoded with `urllib.parse.quote(sid, safe="")`.
  - Enforced `metadata.tenant_slug == current_tenant_slug` and verified `amount_total >= expected_cents`.
- [x] **H2. Account Pre-Hijacking via Unverified Registration + SSO Email Fallback** (`api/app/auth.py`, `api/app/sso.py`, `api/app/my_account.py`, `api/app/users.py`, `api/app/backup.py`)
  - Added `users.email_verified` (`FALSE` on `/api/register` and profile email change, `TRUE` on admin/SSO creation); enforced email uniqueness on `/api/register` and `/api/my-account/profile`; gated SSO email fallback and `/api/my-account/summary` email matching on verified/staff accounts.
- [x] **H3. Client IP Spoofing Bypassing Rate Limiting & Login Lockout** (`api/app/main.py`, `api/app/auth.py`, `api/app/rate_limit.py`)
  - Added `get_client_ip(request)` trusting `X-Forwarded-For` only from `TRUSTED_PROXIES` / private reverse-proxy hops (parsing from rightmost untrusted hop), plus `MAX_KEYS = 10000` eviction bounds on `SlidingWindowLimiter` and `LoginAttemptTracker`.
- [x] **H4. Cross-Tenant Object Storage Read/Overwrite via `default` Tenant Backup Import** (`api/app/tenancy.py`, `api/app/backup.py`)
  - Updated `strip_tenant_prefix()` to strip all leading `tenants/<slug>/` prefixes and reject `..` path traversal; blocked `tenants/`-prefixed keys in `default` tenant exports.
- [x] **H5. AI Assistant Tool Authorization Mismatch (`agendas.submit` → Direct Agenda Mutation)** (`api/app/ai_assistant.py`)
  - Restricted `add_agenda_item`, `update_agenda_item`, and `add_agenda_item_attachment` in `_TOOL_ACCESS` to `agendas.manage`.
- [x] **H6. Unauthenticated Upload to Recent Public Complaints & Unauthenticated Download** (`api/app/complaints.py`, `web/src/modules/complaints/ComplaintsFilePage.jsx`, `web/src/home.jsx`)
  - Issued HMAC-signed `upload_token` on public complaint creation and required it for anonymous document uploads; enforced `is_public_card_enabled("complaints")` (or staff/owner auth) on downloads and restricted `is_confidential` to authenticated owners/staff.
- [ ] **H7. Swarm Port `0.0.0.0:8080` Exposure & `COOKIE_SECURE=false` Default** (`docker-stack.yml`, `scripts/install-vps.sh`)
  - *Deployment note:* `install-vps.sh` already sets `COOKIE_SECURE=true` when `DOMAIN` is configured; `docker-stack.yml` keeps `mode: host` on `:8080` and `COOKIE_SECURE:-false` for local HTTP Colima/Docker Desktop dev—bind `:8080` behind host firewall/Caddy in production.

## Medium Severity
- [x] **M1. CSRF Origin Middleware Bypass (`Origin: null` / Omitted `Origin`) & `SameSite=Strict` on SSO** (`api/app/main.py`, `api/app/sso.py`)
- [x] **M2. OIDC ID Token Validation (`iss` check, required `tid`, & `allowed_domains` for multi-tenant auto-provision)** (`api/app/sso.py`)
- [x] **M3. Stateless Platform Support (`ps.`) Tokens Revoked on Logout** (`api/app/auth.py` `revoked_platform_tokens`)
- [x] **M4. Notification Email Link Poisoning When `APP_BASE_URL` Is Unset** (`api/app/integrations.py` `require_configured=True`)
- [x] **M5. Default `admin`/`admin` Seed (`ADMIN_INITIAL_PASSWORD` Support)** (`api/app/auth.py`)
- [x] **M6. Unguessable Random Suffix on FOIA Request Numbers + `nosniff` Header** (`api/app/records.py`)
- [x] **M7. SSRF DNS-Rebinding Fix (Pinned IP Connection) & Demo-Mode Guard on URL Discovery** (`api/app/codification.py`)
- [x] **M8. Public Visibility Filtering in Public AI Tools (`publish_at`, `expires_at`, `is_public` category)** (`api/app/ai_assistant.py`)
- [x] **M9. Scoped `allowed_tools` on Automated Permit AI Evaluations** (`api/app/ai_assistant.py`)
- [x] **M10. Validated Notice Attachments, `nosniff`, & Safe `attachment_url` Schemes** (`api/app/notices.py`, `api/app/agendas.py`)
- [x] **M11. HSTS Header & Safe `<a href>` Scheme Validation in Frontend** (`scripts/install-vps.sh`, `web/security_headers.demo.conf`, `web/src/home.jsx`, `web/src/modules/agendas/FinalizedAgendasPage.jsx`, `web/src/portal.jsx`)

## Low Severity
- [x] **L1. Verified SMTP TLS (`ssl.create_default_context()`)** (`api/app/integrations.py`)
- [x] **L2. PBKDF2 1024-char Max Length, `create_user` Demo Guard, & `permissions` Allowlist** (`api/app/auth.py`, `api/app/users.py`)
- [x] **L3. Public Form Confirmation Email Rate Limiting** (already covered by `rate_limit.py` `/api/forms/public/*/submit` rule)
- [x] **L4. Added `X-Forwarded-Proto` on `/api/login` in `web/nginx.conf`** (`web/nginx.conf`)
- [ ] **L5. Non-Root Nginx Container & Pinned SeaweedFS Image Tag** (`web/Dockerfile`, `docker-stack.yml`) — deferred to avoid breaking port 80 binding / offline image cache without a dedicated rollout.
- [x] **L6. Clear Inspector Offline `localStorage` Caches on Sign-Out** (`web/src/core/CoreShell.jsx`)
