# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from contextlib import asynccontextmanager, contextmanager, suppress
import asyncio
import logging
import os
import re
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import DataError

from . import (
    agendas as agendas_mod,
    ai_assistant,
    audit,
    audit_routes,
    backup,
    blog,
    body_guard,
    branding,
    docs,
    env,
    feature_gate,
    integrations,
    job_runs,
    migrations,
    my_account,
    notices,
    notifications,
    observability,
    outbox,
    payments,
    permits,
    rate_limit,
    registry,
    search,
    sla,
    sso,
    storage,
    subscriptions,
    tenancy,
    updates,
    users,
)
from .pdf import check as pdf_check, companions as pdf_companions, remediate as pdf_remediate
from .auth import (
    config as auth_config,
    roles as auth_roles,
    routes as auth_routes,
    schema as auth_schema,
    sessions as auth_sessions,
)
from .db import open_pool, pool, raw_connection
from .modules import register_builtin_modules
from .locks import AdvisoryLock
from urllib.parse import urlparse

observability.configure_structured_logging()
logger = logging.getLogger(__name__)
register_builtin_modules()


def _bootstrap_tenant_schema(slug: str, schema: str) -> None:
    with tenancy.tenant_context(slug, schema):
        auth_schema.bootstrap()
        audit.bootstrap()
        job_runs.bootstrap()
        integrations.bootstrap()
        sla.bootstrap()
        payments.bootstrap()
        subscriptions.bootstrap()
        docs.bootstrap()
        notifications.bootstrap()
        registry.bootstrap()
        pdf_companions.bootstrap()
        for mod in registry.get_all_registered_modules():
            mod.bootstrap()
        migrations.run_migrations()


tenancy.register_schema_bootstrapper(_bootstrap_tenant_schema)


@contextmanager
def _advisory_lock(lock_id: int):
    """Acquire a non-blocking Postgres advisory lock so multi-replica jobs do not duplicate."""
    with raw_connection() as conn:
        row = conn.execute("SELECT pg_try_advisory_lock(%s)", (lock_id,)).fetchone()
        if not conn.autocommit:
            conn.commit()
        acquired = bool(row and row[0])
        try:
            yield acquired
        finally:
            if acquired:
                try:
                    conn.execute("SELECT pg_advisory_unlock(%s)", (lock_id,))
                    if not conn.autocommit:
                        conn.commit()
                except Exception:
                    logger.warning("Failed to release advisory lock %s; closing connection", lock_id, exc_info=True)
                    with suppress(Exception):
                        conn.close()


def _run_scheduled_publishing_for_all_tenants() -> None:
    with _advisory_lock(AdvisoryLock.SCHEDULED_PUBLISH) as acquired:
        if not acquired:
            return
        tenants = tenancy.list_active_tenants() if tenancy.is_multi_tenant() else [("default", "public")]
        for slug, schema in tenants:
            with tenancy.tenant_context(slug, schema):
                for label, fn in (
                    ("scheduled_notices", notices.run_scheduled_publishing),
                    ("scheduled_agendas", agendas_mod.run_scheduled_publishing),
                    ("scheduled_blog_posts", blog.run_scheduled_publishing),
                ):
                    try:
                        fn()
                    except Exception:
                        logger.exception("Scheduled publish %s failed for tenant %s", label, slug)


def _run_daily_jobs_for_all_tenants() -> None:
    if auth_config.is_demo_mode():
        return

    with _advisory_lock(AdvisoryLock.DAILY_JOBS) as acquired:
        if not acquired:
            return
        tenants = tenancy.list_active_tenants() if tenancy.is_multi_tenant() else [("default", "public")]
        for slug, schema in tenants:
            with tenancy.tenant_context(slug, schema):
                for label, fn in (
                    ("compliance_digest", permits.run_daily_compliance_digest),
                    ("sla_escalation_digest", sla.run_sla_escalation_digest),
                    ("late_fees_and_delinquency", payments.run_daily_late_fees_and_delinquency),
                    ("recurring_renewals", lambda: permits.run_recurring_renewals(days_ahead=60, send_emails=True)),
                    ("scheduled_offsite_backup", backup.run_scheduled_offsite_backup),
                    ("retention_policies", backup.run_retention_policies),
                ):
                    try:
                        if job_runs.claim_daily_run(label):
                            fn()
                    except Exception as exc:
                        logger.exception("Daily job %s failed for tenant %s", label, slug)
                        job_runs.record_failure(label, f"{type(exc).__name__}: {exc}")


def _warn_plaintext_managed_secrets() -> None:
    if not env.is_managed_hosting() or os.environ.get("CIVICDESK_TEST_PG", "").strip() == "1":
        return
    for var in (
        "PLATFORM_ADMIN_TOKEN",
        "SESSION_SECRET",
        "SECRETS_ENCRYPTION_KEY",
        "SMTP_PASSWORD",
        "GEMINI_API_KEY",
        "META_API_KEY",
        "META_AI_API_KEY",
        "PLATFORM_SUPPORT_PASSWORD",
        "POSTGRES_PASSWORD",
        "S3_SECRET_KEY",
    ):
        if os.environ.get(var, "").strip() and not os.environ.get(f"{var}_FILE", "").strip():
            logger.warning(
                "Managed hosting: %s is supplied via plaintext environment variable instead of %s_FILE secret",
                var,
                var,
            )


DAILY_JOB_CHECK_SECONDS = 600


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001, C901
    _warn_plaintext_managed_secrets()
    body_guard.configure_upload_spool()
    open_pool()
    tenancy.bootstrap()
    rate_limit.ensure_shared_schema()
    tenants = tenancy.list_active_tenants() if tenancy.is_multi_tenant() else [("default", "public")]
    for slug, schema in tenants:
        _bootstrap_tenant_schema(slug, schema)
    digest_task = None
    publish_task = None
    is_test = os.environ.get("CIVICDESK_TEST_PG", "").strip() == "1"
    digest_env = os.environ.get("DAILY_DIGEST_ENABLED", "").strip().lower()
    if digest_env == "true" or (not is_test and digest_env != "false"):
        async def _digest_loop():
            while True:
                # Each job runs at most once a day; checking often means a restart cannot skip one.
                await asyncio.sleep(DAILY_JOB_CHECK_SECONDS)
                try:
                    await run_in_threadpool(_run_daily_jobs_for_all_tenants)
                except Exception:
                    logger.exception("Daily digest loop failed")

        async def _publish_loop():
            while True:
                await asyncio.sleep(60)
                try:
                    await run_in_threadpool(_run_scheduled_publishing_for_all_tenants)
                except Exception:
                    logger.exception("Scheduled publish loop failed")

        digest_task = asyncio.create_task(_digest_loop())
        publish_task = asyncio.create_task(_publish_loop())
    dispatch_env = os.environ.get("OUTBOX_DISPATCH_ENABLED", "").strip().lower()
    if dispatch_env == "true" or (not is_test and dispatch_env != "false"):
        outbox.start_dispatcher()
    yield
    if digest_task:
        digest_task.cancel()
    if publish_task:
        publish_task.cancel()
    await run_in_threadpool(outbox.stop_dispatcher)
    pool.close()


app = FastAPI(
    title="DocketHall API",
    lifespan=lifespan,
    dependencies=[Depends(feature_gate.enforce_feature_switches)],
)
# Added first, so it runs inside the tenant and rate-limit middleware below.
app.add_middleware(body_guard.BodyGuardMiddleware)


_DEMO_BLOCKED_MUTATION_PREFIXES = (
    "/api/users",
    "/api/branding",
    "/api/integrations",
    "/api/system",
    "/api/backup",
    "/api/modules/admin",
    "/api/ai/config",
    "/api/payments/admin",
)


@app.exception_handler(RequestValidationError)
async def refuse_invalid_request(request: Request, exc: RequestValidationError):
    try:
        return await request_validation_exception_handler(request, exc)
    except ValueError:
        # The answer repeats what was sent, and JSON cannot hold NaN or Infinity.
        detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(DataError)
async def refuse_unstorable_text(request: Request, exc: DataError):  # noqa: ARG001
    # PostgreSQL holds every character except NUL, in text and in JSON. Any other DataError is a bug, so let it show.
    if "NUL" not in str(exc) and "\\u0000" not in str(exc):
        raise exc
    return JSONResponse(status_code=400, content={"detail": "The text contains a character that cannot be used."})


@app.middleware("http")
async def demo_mode_infra_guard_middleware(request: Request, call_next):
    if (
        auth_config.is_demo_mode()
        and request.method in ("POST", "PUT", "PATCH", "DELETE")
        and any(request.url.path.startswith(prefix) for prefix in _DEMO_BLOCKED_MUTATION_PREFIXES)
    ):
        return JSONResponse(status_code=403, content={"detail": "This action is disabled in Demo Mode."})
    return await call_next(request)


@app.middleware("http")
async def origin_csrf_middleware(request: Request, call_next):  # noqa: C901, PLR0912
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path not in ("/api/payments/webhook", "/api/utilities/mail-webhook"):
        req_host = (request.headers.get("host") or "").lower()
        app_url = (os.environ.get("APP_BASE_URL") or "").strip()
        parsed_app = urlparse(app_url) if app_url else None
        app_host = (parsed_app.netloc or "").lower() if parsed_app else ""
        require_https = bool((parsed_app and (parsed_app.scheme or "").lower() == "https") or auth_config.COOKIE_SECURE)
        if app_host and not tenancy.is_multi_tenant():
            allowed = {app_host}
        elif tenancy.is_multi_tenant():
            allowed = {req_host} if req_host else set()
        else:
            allowed = {h for h in (req_host, app_host) if h}

        origin = (request.headers.get("origin") or "").strip()
        if origin:
            if origin.lower() == "null":
                return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
            parsed_orig = urlparse(origin)
            orig_host = (parsed_orig.netloc or "").lower()
            orig_scheme = (parsed_orig.scheme or "").lower()
            if not orig_host or not allowed or orig_host not in allowed or (require_https and orig_scheme != "https"):
                return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
        else:
            sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
            if sec_fetch_site == "cross-site":
                return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
            referer = (request.headers.get("referer") or "").strip()
            if referer:
                parsed_ref = urlparse(referer)
                ref_host = (parsed_ref.netloc or "").lower()
                ref_scheme = (parsed_ref.scheme or "").lower()
                if not ref_host or not allowed or ref_host not in allowed or (require_https and ref_scheme != "https"):
                    return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
            elif auth_config.SESSION_COOKIE in request.cookies:
                has_custom_hdr = bool((request.headers.get("x-requested-with") or "").strip())
                if sec_fetch_site != "same-origin" and not has_custom_hdr:
                    return JSONResponse(status_code=403, content={"detail": "Missing Origin or CSRF header"})
    return await call_next(request)


_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _resolve_request_id(raw: str | None) -> str:
    val = (raw or "").strip()
    if val and _SAFE_REQUEST_ID_RE.match(val):
        return val
    return uuid.uuid4().hex[:12]


@app.middleware("http")
async def observability_and_rate_limit_middleware(request: Request, call_next):  # noqa: C901, PLR0912
    req_id = _resolve_request_id(request.headers.get("x-request-id"))
    t0 = time.monotonic()

    if rate_limit.is_rate_limiting_enabled():
        rule = rate_limit.match_rate_limit_rule(request.method, request.url.path)
        if rule:
            rule_key, limit, window = rule
            tenant_slug = tenancy.get_current_tenant_slug() or "default"
            scoped_key = f"{tenant_slug}:{rule_key}"
            client_ip = rate_limit.get_client_ip(request)
            if rate_limit.is_shared_rate_limiting_enabled():
                allowed, remaining, retry_after = await run_in_threadpool(
                    rate_limit.rate_limiter.check, scoped_key, client_ip, limit, window
                )
            else:
                allowed, remaining, retry_after = rate_limit.rate_limiter.check(scoped_key, client_ip, limit, window)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please try again shortly."},
                    headers={
                        "Retry-After": str(retry_after),
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                        "X-Request-ID": req_id,
                    },
                )

    try:
        response = await call_next(request)
    except Exception as exc:
        dur_ms = round((time.monotonic() - t0) * 1000, 1)
        logger.exception(
            "Unhandled API error",
            extra={
                "request_id": req_id,
                "tenant": tenancy.get_current_tenant_slug(),
                "method": request.method,
                "path": request.url.path,
                "status_code": 500,
                "duration_ms": dur_ms,
            },
        )
        await run_in_threadpool(
            observability.send_error_alert,
            type(exc).__name__,
            request.url.path,
            req_id,
        )
        raise

    dur_ms = round((time.monotonic() - t0) * 1000, 1)
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if not (response.headers.get("content-type") or "").startswith("text/html"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if auth_config.COOKIE_SECURE:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    has_auth_hdr = bool(
        request.cookies.get(auth_config.SESSION_COOKIE)
        or (request.headers.get("authorization") or "").strip()
        or (request.headers.get("x-platform-token") or "").strip()
        or (request.headers.get("x-platform-admin-token") or "").strip()
    )
    if request.method == "GET" and response.status_code == 200 and "cache-control" not in response.headers:
        p = request.url.path
        if p in ("/api/branding/logo", "/api/branding/hero"):
            response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=600"
            response.headers["Vary"] = "Host"
        elif not has_auth_hdr and p in (
            "/api/branding",
            "/api/modules/public",
            "/api/codification/public",
            "/api/agendas/public",
            "/api/calendar/public",
            "/api/calendar/programs/public",
            "/api/calendar/facilities/public",
            "/api/records/public",
            "/api/notices/public",
            "/api/forms/public",
            "/api/public/transparency",
            "/api/blog/public",
            "/api/gallery/public/albums",
            "/api/pages/public",
            "/api/directory/public",
            "/api/docs/public",
            "/api/subscriptions/topics",
            "/api/ai/public/status",
            "/api/permits/public/catalog",
        ):
            response.headers["Cache-Control"] = "public, max-age=30, stale-while-revalidate=60"
            response.headers["Vary"] = "Host, Cookie, Authorization"
        else:
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["Vary"] = "Host, Cookie, Authorization"
    elif "cache-control" not in response.headers and has_auth_hdr:
        response.headers["Cache-Control"] = "private, no-store"
    if response.status_code >= 500:
        await run_in_threadpool(
            observability.send_error_alert,
            f"HTTP_{response.status_code}",
            request.url.path,
            req_id,
        )
    logger.info(
        "api_request",
        extra={
            "request_id": req_id,
            "tenant": tenancy.get_current_tenant_slug(),
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": dur_ms,
        },
    )
    return response


@app.middleware("http")
async def tenant_middleware(request: Request, call_next):
    path = request.url.path
    if path == "/api/health" or path.startswith("/api/platform/"):
        return await call_next(request)
    resolved = await run_in_threadpool(
        tenancy.resolve_tenant_for_request,
        request.headers.get("host", ""),
        request.headers.get("x-tenant-slug", ""),
    )
    if resolved is None:
        return JSONResponse(status_code=404, content={"detail": "Unknown tenant"})
    slug, schema = resolved
    with tenancy.tenant_context(slug, schema):
        return await call_next(request)


app.include_router(tenancy.router)
app.include_router(auth_routes.router)
app.include_router(audit_routes.router)
app.include_router(users.router)
app.include_router(branding.router)
app.include_router(integrations.router)
app.include_router(outbox.router)
app.include_router(sso.router)
app.include_router(sla.router)
app.include_router(payments.router)
app.include_router(pdf_check.router)
app.include_router(pdf_remediate.router, prefix="/api/pdf", tags=["pdf"])
app.include_router(pdf_companions.router)
app.include_router(my_account.router)
app.include_router(notifications.router)
app.include_router(subscriptions.router)
app.include_router(docs.router)
app.include_router(backup.router)
app.include_router(registry.router)
app.include_router(search.router)
app.include_router(updates.router)
app.include_router(ai_assistant.router)

for mod in registry.get_all_registered_modules():
    for r in mod.routers:
        app.include_router(r, dependencies=[Depends(registry.require_module_enabled(mod.id))])


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ready")
def readiness(request: Request):
    peer = request.client.host if getattr(request, "client", None) and request.client.host else ""
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    is_local_probe = peer in ("127.0.0.1", "::1", "testclient") and not xff
    show_checks = is_local_probe
    if not is_local_probe:
        user = auth_sessions.current_user(request)
        if not user:
            return JSONResponse(status_code=401, content={"detail": "Not authenticated"})
        show_checks = auth_roles.has_permission(user, "settings.manage")
    ok, checks = observability.check_readiness(pool, storage.get_storage_client, agendas_mod._bucket)
    if not ok:
        payload = {"status": "degraded", "checks": checks} if show_checks else {"status": "degraded"}
        return JSONResponse(status_code=503, content=payload)
    return {"status": "ready", "checks": checks} if show_checks else {"status": "ready"}
