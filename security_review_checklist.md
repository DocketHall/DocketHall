# DocketHall Security & Secure-Development Checklist

Actionable checklist of architectural, operational, and developer-experience improvements identified in the DocketHall security review.

## A. Sync-vs-Async & DB Pool-Exhaustion Hazards
- [x] **Default to synchronous `def` route handlers** for endpoints that do not need `await file.read(...)` or `StreamingResponse`; when `async def` is required, immediately delegate blocking work via `run_in_threadpool`.
- [x] **Extend `scripts/security_guard.py` (Rule 12)** to flag `pool.connection()`, `_storage()`, `staged_object(`, or `send_direct_email(` directly inside `async def` handlers (outside a nested `def` passed to `run_in_threadpool`).
- [x] **Extend `scripts/security_guard.py` (Rule 12)** to flag `staged_object(`, `copy_object(`, or `send_direct_email(` nested inside a `with pool.connection()` block.
- [x] **Add DB pool checkout & statement timeouts** in [`api/app/db.py`](file:///Users/hankinsr/civic/civicdesk/api/app/db.py): configure `timeout=10.0` on `ConnectionPool` and set a Postgres `statement_timeout` (e.g., `options="-c statement_timeout=30000"`).

## B. Distributed Rate Limiting & Account Lockout
- [ ] **Keep Nginx `limit_req` at the edge** as the first line of defense for coarse flood protection.
- [ ] **Back `LoginAttemptTracker` and `SlidingWindowLimiter` with shared state** in [`api/app/rate_limit.py`](file:///Users/hankinsr/civic/civicdesk/api/app/rate_limit.py) (Redis or a Postgres `UNLOGGED TABLE`) when running `replicas > 1` so lockouts and rate limits survive restarts and apply cluster-wide.

## C. Transactional Object-Storage Cleanup
- [ ] **Add a shared post-commit cleanup helper** (e.g., `StorageCleanupBag` / `post_commit_delete` in `api/app/storage.py`) that wraps `with pool.connection() as conn:` so S3/MinIO deletions only execute after the DB transaction commits.
- [ ] **Add an AST check in [`scripts/security_guard.py`](file:///Users/hankinsr/civic/civicdesk/scripts/security_guard.py)** forbidding `_remove_storage_objects(` or `.remove_object(` inside a `with pool.connection()` scope.

## D. Centralized Audit Logging
- [ ] **Expand `scripts/security_guard.py` (Rule 26)** to require `record_audit(` (or an explicit `# audit-exempt: <reason>` comment) on all `@router.delete` and `@router.post` / `@router.patch` staff and admin handlers across `api/app/`.

## E. Secrets & Session Lifecycle Hygiene
- [ ] **Standardize on `*_FILE` Docker secrets** in [`docker-stack.yml`](file:///Users/hankinsr/civic/civicdesk/docker-stack.yml) for sensitive credentials (`PLATFORM_ADMIN_TOKEN`, `SESSION_SECRET`, `SMTP_PASSWORD`, `GEMINI_API_KEY`, `PLATFORM_SUPPORT_PASSWORD`).
- [ ] **Warn on plaintext secrets in managed hosting** in [`api/app/main.py`](file:///Users/hankinsr/civic/civicdesk/api/app/main.py): emit a startup warning when `is_managed_hosting()` is true and sensitive secrets are supplied via plaintext environment variables instead of `*_FILE`.
- [ ] **Add optional TOTP 2FA** for privileged `admin` and `infra_admin` roles.
- [ ] **Require recent re-authentication** (e.g., password confirmation within the last 10 minutes) for destructive infrastructure actions (`POST /api/backup/import`, `POST /api/system/upgrade`, and `/api/platform/tenants`).

## F. Nginx & API Routing Parity
- [ ] **Deduplicate Nginx rate-limit blocks** by extracting shared `limit_req` `location` blocks from [`web/nginx.conf`](file:///Users/hankinsr/civic/civicdesk/web/nginx.conf) and [`web/nginx.demo.conf`](file:///Users/hankinsr/civic/civicdesk/web/nginx.demo.conf) into a shared `nginx_rate_limits.conf` included by both.
- [ ] **Add a route-parity unit test** in `tests/` that inspects FastAPI `app.routes` for all unauthenticated/public mutating endpoints and asserts each path pattern is covered in both [`api/app/rate_limit.py`](file:///Users/hankinsr/civic/civicdesk/api/app/rate_limit.py) and the shared Nginx rate-limit config.

---

## Prioritized Rollout

### Quick Wins (Low Effort, High Leverage)
- [x] Configure `ConnectionPool(..., timeout=10.0)` and `statement_timeout` in [`api/app/db.py`](file:///Users/hankinsr/civic/civicdesk/api/app/db.py).
- [ ] Expand [`scripts/security_guard.py`](file:///Users/hankinsr/civic/civicdesk/scripts/security_guard.py) AST checks for `async def` blocking calls, in-transaction S3 calls/deletes, and audit coverage.
- [ ] Extract shared Nginx rate-limit `location` blocks and add the route-parity test in `tests/`.
- [ ] Add startup warnings in [`api/app/main.py`](file:///Users/hankinsr/civic/civicdesk/api/app/main.py) for plaintext secrets in managed hosting.

### Medium-Term
- [ ] Introduce `StorageCleanupBag` / `post_commit_delete` helper for post-commit object-storage cleanup.
- [ ] Migrate sensitive stack variables in [`docker-stack.yml`](file:///Users/hankinsr/civic/civicdesk/docker-stack.yml) to `*_FILE` Docker secrets.
- [ ] Require recent re-authentication on destructive admin/infra endpoints.

### Longer-Term
- [ ] Back [`api/app/rate_limit.py`](file:///Users/hankinsr/civic/civicdesk/api/app/rate_limit.py) limiters and login lockout tracking with Redis or Postgres `UNLOGGED TABLE` for multi-replica deployments.
- [ ] Implement optional TOTP 2FA for `admin` and `infra_admin` accounts.
