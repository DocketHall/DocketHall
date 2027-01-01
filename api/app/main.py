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

from contextlib import asynccontextmanager
import logging
import os

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import DataError

from .answers.refused import answer_refusals
from . import ai_assistant, background, backup, branding, docs, env, integrations, mcp, registry, search, sla, storage, subscriptions
from .accounts import audit_routes, my_account, notifications, residency_routes, users
from .limits import rate_limit
from .messages import outbox
from .middleware import body_guard
from .monitoring import observability
from .registry import feature_gate, routes as registry_routes
from .setup import startup, updates
from .sign_in import sso
from .subscriptions import newsletter_digests
from .tenancy import hosted_cities
from .pdf import check as pdf_check
from .pdf_accessibility import archive as pdf_archive, public_routes as pdf_public, remediate as pdf_remediate
from .pdf_accessibility import remediation_requests as pdf_requests, review_routes as pdf_reviews
from .pdf_accessibility import settings_routes as pdf_settings, web_version_routes as pdf_web_versions
from .sign_in import routes as auth_routes
from .auth import (
    roles as auth_roles,
    sessions as auth_sessions,
    token_routes,
    tokens as auth_tokens,
)
from .registry import all_permissions_catalog
from .saving.ask_first import HeadersMiddleware
from .db import pool, tenant_state
from .env import settings as env_settings
from .values.field_errors import is_unstorable_text
from .main_models import HealthOut, ReadyOut
from .middleware.csrf import origin_csrf_middleware
from .middleware.demo_mode import demo_mode_infra_guard_middleware
from .middleware.request_log import observability_and_rate_limit_middleware
from .middleware.tenant import tenant_middleware
from .payments.routes import router as payments_router

observability.configure_structured_logging()
observability.keep_queries_out_of_access_log()
logger = logging.getLogger(__name__)


def _warn_plaintext_managed_secrets() -> None:
    if not env.is_managed_hosting() or env_settings.dockethall_test_pg.strip() == "1":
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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    startup.prepare()
    _warn_plaintext_managed_secrets()
    jobs, send_messages = background.configured()
    is_test = env_settings.dockethall_test_pg.strip() == "1"
    work = background.BackgroundWork(jobs=jobs, send_messages=send_messages, log_metrics=jobs or not is_test)
    work.start()
    yield
    await work.stop()
    pool.close()


app = FastAPI(
    title="DocketHall API",
    lifespan=lifespan,
    dependencies=[Depends(feature_gate.enforce_feature_switches)],
)
# Added first, so it runs inside the tenant and rate-limit middleware below.
app.add_middleware(body_guard.BodyGuardMiddleware)
app.add_middleware(HeadersMiddleware)


answer_refusals(app)

_MAX_ERRORS_SHOWN = 100


@app.exception_handler(RequestValidationError)
async def refuse_invalid_request(_request: Request, exc: RequestValidationError):
    # Without what was sent: repeating a large body holds up every other request, and JSON cannot hold NaN or Infinity.
    detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()[:_MAX_ERRORS_SHOWN]]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(DataError)
async def refuse_unstorable_text(_request: Request, exc: DataError):
    # Any other DataError is a bug, so let it show.
    if not is_unstorable_text(exc):
        raise exc
    return JSONResponse(status_code=400, content={"detail": "The text contains a character that cannot be used."})


# The last one added runs first: tenant, then request log and rate limit, CSRF, demo mode, body guard.
app.middleware("http")(demo_mode_infra_guard_middleware)
app.middleware("http")(origin_csrf_middleware)
app.middleware("http")(observability_and_rate_limit_middleware)
app.middleware("http")(tenant_middleware)


app.include_router(hosted_cities.router)
app.include_router(auth_routes.router)
app.include_router(token_routes.router)
app.include_router(token_routes.admin_router)
auth_tokens.set_permissions_catalog_provider(all_permissions_catalog)
auth_tokens.set_client_ip_provider(rate_limit.get_client_ip)
app.include_router(audit_routes.router)
app.include_router(users.router)
app.include_router(branding.router)
app.include_router(integrations.router)
app.include_router(outbox.router)
app.include_router(sso.router)
app.include_router(sla.router)
app.include_router(payments_router)
app.include_router(pdf_check.router)
app.include_router(pdf_remediate.router, prefix="/api/pdf", tags=["pdf"])
app.include_router(pdf_web_versions.router)
app.include_router(pdf_reviews.router)
app.include_router(pdf_requests.router)
app.include_router(pdf_settings.router)
app.include_router(pdf_public.router)
app.include_router(pdf_archive.router)
app.include_router(my_account.router)
app.include_router(residency_routes.my_router)
app.include_router(residency_routes.router)
app.include_router(notifications.router)
app.include_router(subscriptions.router)
app.include_router(newsletter_digests.public_router)
app.include_router(docs.router)
app.include_router(backup.router)
app.include_router(registry_routes.router)
app.include_router(search.router)
app.include_router(updates.router)
app.include_router(ai_assistant.router)
app.include_router(mcp.router)


def include_module(mod: registry.CivicModule) -> None:
    """Add a module's routes. They answer 404 while the city has it switched off."""
    for r in mod.routers:
        app.include_router(r, dependencies=[Depends(registry.require_module_enabled(mod.id))])


for mod in registry.get_all_registered_modules():
    include_module(mod)


@app.get("/api/health", response_model=HealthOut, response_model_exclude_unset=True)
def health():
    return {"status": "ok"}


@app.get("/api/ready", response_model=ReadyOut, response_model_exclude_unset=True)
def readiness(request: Request):
    client = getattr(request, "client", None)
    peer = client.host if client and client.host else ""
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    is_local_probe = peer in ("127.0.0.1", "::1", "testclient") and not xff
    show_checks = names_cities = is_local_probe
    if not is_local_probe:
        user = auth_sessions.current_user(request)
        if not user:
            return JSONResponse(status_code=401, content={"detail": "Not authenticated"})
        show_checks, names_cities = auth_roles.has_permission(user, "settings.manage"), auth_sessions.can_manage_infra(user)
    ok, checks = observability.check_readiness(pool, storage.get_storage_client, storage.document_bucket)
    if closed := tenant_state.cities_set_aside():
        # Which cities these are is for whoever runs the server, not for the staff of another city.
        ok, checks["cities"] = False, {"ok": False, **({"not_brought_up_to_date": closed} if names_cities else {})}
    if not ok:
        payload = {"status": "degraded", "checks": checks} if show_checks else {"status": "degraded"}
        return JSONResponse(status_code=503, content=payload)
    return {"status": "ready", "checks": checks} if show_checks else {"status": "ready"}
