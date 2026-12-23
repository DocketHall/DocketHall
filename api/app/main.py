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
    metrics,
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
from .env import settings as env_settings
from .middleware.csrf import origin_csrf_middleware
from .middleware.demo_mode import demo_mode_infra_guard_middleware
from .middleware.request_log import observability_and_rate_limit_middleware
from .middleware.tenant import tenant_middleware
from .modules import register_builtin_modules
from .locks import AdvisoryLock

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
    if not env.is_managed_hosting() or env_settings.civicdesk_test_pg.strip() == "1":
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
    env_settings.validate()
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
    metrics_task = None
    is_test = env_settings.civicdesk_test_pg.strip() == "1"
    digest = env_settings.daily_digest_enabled
    if digest is True or (not is_test and digest is not False):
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

        async def _metrics_loop():
            while True:
                await asyncio.sleep(metrics.LOG_SECONDS)
                try:
                    await run_in_threadpool(metrics.log_snapshot)
                except Exception:
                    logger.exception("Recording metrics failed")

        metrics_task = asyncio.create_task(_metrics_loop())
        digest_task = asyncio.create_task(_digest_loop())
        publish_task = asyncio.create_task(_publish_loop())
    dispatch = env_settings.outbox_dispatch_enabled
    if dispatch is True or (not is_test and dispatch is not False):
        outbox.start_dispatcher()
    yield
    if digest_task:
        digest_task.cancel()
    if publish_task:
        publish_task.cancel()
    if metrics_task:
        metrics_task.cancel()
    await run_in_threadpool(outbox.stop_dispatcher)
    pool.close()


app = FastAPI(
    title="DocketHall API",
    lifespan=lifespan,
    dependencies=[Depends(feature_gate.enforce_feature_switches)],
)
# Added first, so it runs inside the tenant and rate-limit middleware below.
app.add_middleware(body_guard.BodyGuardMiddleware)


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


# The last one added runs first: tenant, then request log and rate limit, CSRF, demo mode, body guard.
app.middleware("http")(demo_mode_infra_guard_middleware)
app.middleware("http")(origin_csrf_middleware)
app.middleware("http")(observability_and_rate_limit_middleware)
app.middleware("http")(tenant_middleware)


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
    ok, checks = observability.check_readiness(pool, storage.get_storage_client, agendas_mod.document_bucket)
    if not ok:
        payload = {"status": "degraded", "checks": checks} if show_checks else {"status": "degraded"}
        return JSONResponse(status_code=503, content=payload)
    return {"status": "ready", "checks": checks} if show_checks else {"status": "ready"}
