## Summary
<!-- Briefly describe what this PR changes and why. -->

## Security & Hardening Checklist
- [ ] **Auth & RBAC:** New routes use explicit `Depends(require_user)` / `Depends(require_permission(...))` (avoid adding to `INLINE_AUTH_ROUTES` in `tests/rules/test_routes.py`).
- [ ] **Tenancy & Storage:** File reads/writes/deletes go through `get_storage_client()` (`TenantStorage`); background tasks preserve `tenant_context`.
- [ ] **Input & I/O Bounds:** Pydantic models use `bounded_types` (or `Field(..., max_length=...)`), `Form(...)` params have `max_length`, and HTTP/file/stream reads are byte-bounded.
- [ ] **SSRF & URLs:** Outbound fetches use `ssrf_safe_urlopen` + `read_bounded_bytes`; frontend URLs use `safeHttpUrl` / `isExternalHttpUrl` from `web/src/core/safeUrl.js`.
- [ ] **Async & Subprocess:** Blocking PDF/OCR/subprocess calls inside `async def` handlers are offloaded via `run_in_threadpool()`.
- [ ] **Negative Tests:** Added tests beside the feature in `tests/features/` covering 401/403, cross-tenant isolation, and demo-mode guards where applicable.

## Verification
- [ ] `./scripts/test-docker.sh`
- [ ] `cd web && npm run lint && npm run typecheck && npm test && npm run build`
- [ ] `python3 scripts/security_guard.py && ruff check api/app tests/ scripts/`
