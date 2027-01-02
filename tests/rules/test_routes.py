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

"""Routes."""

from __future__ import annotations

import ast
import sys
import unittest

from app.main import app
from fastapi.routing import APIRoute

from tests.support.paths import REPO


def _iter_api_routes(fastapi_app):
    """Yield (path, methods, name) for all APIRoutes, supporting FastAPI 0.168+ _IncludedRouter."""
    for route in fastapi_app.routes:
        if isinstance(route, APIRoute):
            yield route.path, route.methods or (), route.name
        elif hasattr(route, "effective_route_contexts"):
            for ctx in route.effective_route_contexts():
                if isinstance(ctx.original_route, APIRoute):
                    yield ctx.path_format, ctx.original_route.methods or (), ctx.original_route.name

ROOT = REPO

API_APP = ROOT / "api" / "app"

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}

# Auth dependency callables recognized on routers, route decorators, or endpoint parameters.
AUTH_DEP_NAMES = {
    "require_user",
    "require_admin",
    "require_admin_recent_reauth",
    "require_authenticated",
    "require_session_admin",
    "require_session_authenticated",
    "require_staff_session",
    "require_infra_admin",
    "require_recent_reauth",
    "require_permission",
    "require_all_permissions",
    "require_licensing_staff",
    "get_staff_user",
    "get_agenda_manager",
    "get_agenda_worker",
    "get_board_worker",
    "get_agenda_viewer_user",
    "get_council_or_staff_user",
    "require_ai_user",
    "require_billing_staff",
    "_require_mcp_user",
    "_require_platform_token",
    "_require_sla_viewer",
    "_require_alert_manager",
    "_require_bulletin_writer",
    "require_utilities_staff",
    "require_pdf_tools",
    "require_document_staff",
}

# Truly public routes (portal, health, login/SSO, public lookups, signed webhooks).
PUBLIC_ROUTES: set[tuple[str, str]] = {
    # Health / readiness
    ("GET", "/api/health"),
    ("GET", "/api/ready"),
    # Stateless MCP endpoint returns 405 for GET/DELETE
    ("GET", "/api/mcp"),
    ("DELETE", "/api/mcp"),
    # Auth / SSO / session lifecycle
    ("POST", "/api/login"),
    ("POST", "/api/logout"),
    ("POST", "/api/register"),
    ("POST", "/api/demo-login"),
    ("POST", "/api/password-reset/request"),
    ("POST", "/api/password-reset/check"),
    ("POST", "/api/password-reset/confirm"),
    ("GET", "/api/auth/sso-providers"),
    ("GET", "/api/auth/o365/login"),
    ("GET", "/api/auth/o365/callback"),
    ("GET", "/api/auth/o365/confirmed"),
    # Public branding, modules & help docs
    ("GET", "/api/branding"),
    ("GET", "/api/branding/hero"),
    ("GET", "/api/branding/logo"),
    ("GET", "/api/modules/public"),
    ("GET", "/api/docs/public"),
    ("POST", "/api/docs/feedback"),
    # Public portal search, transparency & OpenGraph share cards
    ("GET", "/api/public/search"),
    ("GET", "/api/public/share-card"),
    ("GET", "/api/public/transparency"),
    ("GET", "/api/public/performance"),
    ("GET", "/api/public/performance.csv"),
    # Public AI assistant
    ("GET", "/api/ai/public/status"),
    ("POST", "/api/ai/public/command/stream"),
    # Public Agendas
    ("GET", "/api/agendas/boards/public"),
    ("GET", "/api/agendas/public"),
    ("GET", "/api/agendas/public/speaker-signups/cancel"),
    ("POST", "/api/agendas/public/speaker-signups/cancel"),
    ("GET", "/api/agendas/public/{agenda_id}"),
    ("GET", "/api/agendas/public/{agenda_id}/captions.vtt"),
    ("POST", "/api/agendas/public/{agenda_id}/comments"),
    ("GET", "/api/agendas/public/{agenda_id}/live-board"),
    ("GET", "/api/agendas/public/{agenda_id}/minutes.pdf"),
    ("GET", "/api/agendas/public/{agenda_id}/packet.pdf"),
    ("GET", "/api/agendas/public/{agenda_id}/packet-print.pdf"),
    ("GET", "/api/agendas/public/{agenda_id}/speakers"),
    ("POST", "/api/agendas/public/{agenda_id}/speakers"),
    # Public Blog & RSS
    ("GET", "/api/blog/public"),
    ("GET", "/api/blog/public/categories/{category_id}/image"),
    ("POST", "/api/blog/public/posts/{post_id}/comments"),
    ("GET", "/api/blog/public/posts/{post_id}/image"),
    ("GET", "/api/blog/public/posts/{slug_or_id}"),
    ("GET", "/api/blog/rss.xml"),
    # Public Calendar, Facility Reservations & Programs
    ("GET", "/api/calendar/public"),
    ("GET", "/api/calendar/public/ics"),
    ("GET", "/api/calendar/public/feed.ics"),
    ("GET", "/api/calendar/facilities/public"),
    ("GET", "/api/calendar/facilities/public/{fac_id}/price"),
    ("GET", "/api/calendar/reservations/public/confirm"),
    ("POST", "/api/calendar/reservations/public/confirm"),
    ("POST", "/api/calendar/reservations/public"),
    ("GET", "/api/calendar/reservations/public-lookup"),
    ("GET", "/api/calendar/programs/public"),
    ("GET", "/api/calendar/programs/registrations/public-lookup"),
    ("POST", "/api/calendar/programs/{program_id}/register"),
    # Public spot reservations (the unguessable order number is the credential)
    ("GET", "/api/calendar/spots/public"),
    ("GET", "/api/calendar/spots/public/maps/{map_id}/waitlist"),
    ("GET", "/api/calendar/spots/public/periods/{period_id}/maps/{map_id}"),
    ("POST", "/api/calendar/spots/public/orders"),
    ("GET", "/api/calendar/spots/public/orders/{order_number}"),
    ("DELETE", "/api/calendar/spots/public/orders/{order_number}"),
    ("POST", "/api/calendar/spots/public/orders/{order_number}/details"),
    ("POST", "/api/calendar/spots/public/orders/{order_number}/pay-later"),
    ("POST", "/api/calendar/spots/public/orders/{order_number}/extend"),
    ("GET", "/api/calendar/spots/public/confirm"),
    ("POST", "/api/calendar/spots/public/confirm"),
    # Public Codification
    ("GET", "/api/codification/public"),
    ("GET", "/api/codification/public/full.pdf"),
    # Public Complaints & 311
    ("POST", "/api/complaints/public"),
    ("GET", "/api/complaints/public-log"),
    ("GET", "/api/complaints/public-lookup"),
    ("POST", "/api/complaints/work-orders/public"),
    ("POST", "/api/complaints/work-orders/public/photo"),
    ("GET", "/api/complaints/work-orders/public-lookup"),
    # Public Directory, Forms, Gallery, Notices, Pages, Permits, Records, Subscriptions
    ("GET", "/api/directory/public"),
    ("GET", "/api/fees/public"),
    ("GET", "/api/forms/public"),
    ("GET", "/api/forms/public/{form_id}/closed"),
    ("POST", "/api/forms/public/{form_id}/submit"),
    ("GET", "/api/gallery/public/albums"),
    ("GET", "/api/gallery/public/albums/{album_ref}"),
    ("GET", "/api/gallery/public/photos/{photo_id}/image"),
    ("POST", "/api/gallery/public/photos/{photo_id}/like"),
    ("GET", "/api/notices/public"),
    ("GET", "/api/notices/public/{notice_id}/attachment"),
    ("POST", "/api/notices/public/{notice_id}/respond"),
    ("GET", "/api/pages/public"),
    ("GET", "/api/pages/public/accessibility-results"),
    ("GET", "/api/permits/public/catalog"),
    ("GET", "/api/permits/public/lookup"),
    # Needs the code printed on a permit: its number, address and status
    ("GET", "/api/permits/public/verify"),
    ("GET", "/api/records/public"),
    ("GET", "/api/records/public/filters"),
    ("GET", "/api/records/public/files/{file_id}/download"),
    # Accessibility help: city contact details, and the list of published documents marked exempt
    ("GET", "/api/pdf/public/accessibility-contact"),
    ("GET", "/api/pdf/public/archive"),
    ("GET", "/api/pdf/public/archive/{source_type}/{source_id}/file"),
    ("GET", "/api/pdf/public/companions"),
    ("GET", "/api/pdf/public/companions/{source_type}/{source_id}"),
    ("POST", "/api/pdf/public/remediation-requests"),
    ("POST", "/api/records/requests/public"),
    ("GET", "/api/records/requests/public-download/{request_number}"),
    ("GET", "/api/records/requests/public-lookup"),
    ("GET", "/api/subscriptions/topics"),
    ("POST", "/api/subscriptions/subscribe"),
    ("GET", "/api/subscriptions/confirm"),
    ("GET", "/api/subscriptions/unsubscribe"),
    ("POST", "/api/subscriptions/confirm"),
    ("POST", "/api/subscriptions/unsubscribe"),
    ("GET", "/api/subscriptions/bulletins/{slug}"),
    # Public Payments & Signed Webhooks
    ("GET", "/api/payments/config"),
    ("GET", "/api/payments/bills/public-lookup"),
    ("POST", "/api/payments/public/bills/contest"),
    ("GET", "/api/payments/public/bills/{reference_number}/receipt.pdf"),
    ("POST", "/api/payments/verify-session"),
    ("POST", "/api/payments/webhook"),
    ("POST", "/api/utilities/mail-webhook"),
}

# Routes that enforce conditional auth / card-flag / token checks inline via `current_user(request)`
# rather than a FastAPI Depends(...) guard. Keep this list minimal and prefer explicit Depends(...).
INLINE_AUTH_ROUTES: set[tuple[str, str]] = {
    ("GET", "/api/me"),
    ("GET", "/api/modules"),
    ("GET", "/api/docs"),
    ("GET", "/api/notifications/pending"),
    ("GET", "/api/agendas/public/{agenda_id}/documents/{doc_id}/file"),
    ("GET", "/api/codification/sections/{section_id}/pdf"),
    ("GET", "/api/codification/images/{section_id}/{filename}"),
    ("GET", "/api/complaints/settings"),
    ("GET", "/api/complaints/documents/{doc_id}/download"),
    ("POST", "/api/complaints/{complaint_id}/documents"),
    ("POST", "/api/payments/checkout"),
}

# Combined allowlist; adding any new unauthenticated route MUST be consciously added and reviewed.
PUBLIC_AND_INLINE_AUTH_ROUTES: set[tuple[str, str]] = PUBLIC_ROUTES | INLINE_AUTH_ROUTES

_MOUNT_PREFIX_BY_PKG = {
    "agendas": "/api/agendas",
    "backup": "/api/backup",
    "blog": "/api/blog",
    "complaints": "/api/complaints",
    "payments": "/api/payments",
    "permits": "/api/permits",
    "codification": "/api/codification",
    "reservations": "/api/calendar",
    "utilities": "/api/utilities",
}

_FILE_PREFIX_OVERRIDE = {
    "pdf_accessibility/remediate.py": "/api/pdf",
}

def _expr_has_auth(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id in AUTH_DEP_NAMES:
            return True
        if isinstance(sub, ast.Attribute) and sub.attr in AUTH_DEP_NAMES:
            return True
    return False

def _get_str_kw(call: ast.Call, key: str) -> str:
    for kw in call.keywords:
        if kw.arg == key and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return kw.value.value
    return ""

def _ast_unauthenticated_routes() -> set[tuple[str, str]]:  # noqa: C901, PLR0912
    found: set[tuple[str, str]] = set()
    for path in sorted(API_APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        router_prefix: dict[str, str] = {}
        router_has_auth: dict[str, bool] = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                fn = node.value.func
                fn_name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                if fn_name == "APIRouter":
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            router_prefix[tgt.id] = _get_str_kw(node.value, "prefix")
                            router_has_auth[tgt.id] = _expr_has_auth(node.value)
        rel = path.relative_to(API_APP).as_posix()
        # The nearest package around the file that is mounted somewhere: a module may keep its routes in packages of its own.
        mounted = next((_MOUNT_PREFIX_BY_PKG[name] for name in reversed(path.relative_to(API_APP).parts[:-1]) if name in _MOUNT_PREFIX_BY_PKG), "")
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                method = dec.func.attr.lower()
                if method not in HTTP_METHODS:
                    continue
                rname = dec.func.value.id if isinstance(dec.func.value, ast.Name) else ""
                if rname not in ("router", "app", "public_router") and rname not in router_prefix:
                    continue
                if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                    route_path = dec.args[0].value
                else:
                    route_path = _get_str_kw(dec, "path")
                has_auth = router_has_auth.get(rname, False) or _expr_has_auth(dec) or _expr_has_auth(node.args)
                if not has_auth:
                    local_prefix = router_prefix.get(rname, "")
                    full_prefix = local_prefix or _FILE_PREFIX_OVERRIDE.get(rel, "") or mounted
                    full_path = (full_prefix.rstrip("/") + "/" + route_path.lstrip("/")) if route_path else full_prefix
                    full_path = full_path.rstrip("/") or "/"
                    found.add((method.upper(), full_path))
    return found

def _collect_live_dep_names(dependant, seen: set[int] | None = None) -> set[str]:
    if seen is None:
        seen = set()
    names: set[str] = set()
    call = getattr(dependant, "call", None)
    if call is not None and id(call) not in seen:
        seen.add(id(call))
        name = getattr(call, "__name__", "")
        qual = getattr(call, "__qualname__", "")
        if name:
            names.add(name)
        if qual:
            names.add(qual)
        # Inspect closure functions (e.g. require_permission(...) returns _dep)
        if ".<locals>." in qual:
            names.add(qual.split(".<locals>.", 1)[0])
    for sub in getattr(dependant, "dependencies", []) or []:
        names |= _collect_live_dep_names(sub, seen)
    return names


class RoutesTests(unittest.TestCase):
    def test_openapi_schema_builds_cleanly(self):
        schema = app.openapi()
        self.assertIn("paths", schema)
        self.assertGreater(len(schema["paths"]), 100)

    def test_no_duplicate_method_path_routes(self):
        seen = {}
        duplicates = []
        for path, methods, name in _iter_api_routes(app):
            for method in methods:
                if method in ("HEAD", "OPTIONS"):
                    continue
                key = (method, path)
                if key in seen:
                    duplicates.append((key, seen[key], name))
                else:
                    seen[key] = name
        self.assertEqual(duplicates, [], f"Duplicate routes detected: {duplicates}")

    def test_expected_router_prefixes_present(self):
        paths = {path for path, _, _ in _iter_api_routes(app)}
        expected_prefixes = (
            "/api/health",
            "/api/login",
            "/api/users",
            "/api/backup",
            "/api/agendas",
            "/api/permits",
            "/api/payments",
            "/api/complaints",
            "/api/records",
            "/api/codification",
            "/api/blog",
            "/api/pages",
            "/api/calendar",
            "/api/directory",
            "/api/fees",
            "/api/forms",
            "/api/notices",
            "/api/public",
            "/api/subscriptions",
        )
        for prefix in expected_prefixes:
            self.assertTrue(
                any(p.startswith(prefix) for p in paths),
                f"Expected router prefix missing from FastAPI app: {prefix}",
            )

    def test_ast_all_routes_require_auth_or_are_allowlisted(self):
        unauth = _ast_unauthenticated_routes()
        unexpected = sorted(unauth - PUBLIC_AND_INLINE_AUTH_ROUTES)
        stale = sorted(PUBLIC_AND_INLINE_AUTH_ROUTES - unauth)
        self.assertEqual(
            unexpected,
            [],
            "Unauthenticated routes not in PUBLIC_AND_INLINE_AUTH_ROUTES — add an auth "
            f"dependency or explicitly audit and allowlist them: {unexpected}",
        )
        self.assertEqual(
            stale,
            [],
            f"Stale entries in PUBLIC_AND_INLINE_AUTH_ROUTES (route removed or now requires auth): {stale}",
        )

    def test_live_app_routes_require_auth_or_are_allowlisted(self):  # noqa: C901
        try:
            from fastapi.routing import APIRoute
        except ImportError:
            self.skipTest("fastapi not installed in host Python (runs in Docker / CI)")

        api_dir = str(ROOT / "api")
        if api_dir not in sys.path:
            pass

        from app.main import app

        unauth: set[tuple[str, str]] = set()
        for route in app.routes:
            if isinstance(route, APIRoute):
                dep_names = _collect_live_dep_names(route.dependant)
                if dep_names & AUTH_DEP_NAMES:
                    continue
                norm_path = route.path.rstrip("/") or "/"
                for method in (route.methods or set()) - {"HEAD", "OPTIONS"}:
                    unauth.add((method.upper(), norm_path))
            elif hasattr(route, "effective_route_contexts"):
                for ctx in route.effective_route_contexts():
                    if not isinstance(ctx.original_route, APIRoute):
                        continue
                    dep_names = _collect_live_dep_names(ctx.dependant)
                    if dep_names & AUTH_DEP_NAMES:
                        continue
                    norm_path = ctx.path_format.rstrip("/") or "/"
                    for method in (ctx.original_route.methods or set()) - {"HEAD", "OPTIONS"}:
                        unauth.add((method.upper(), norm_path))

        unexpected = sorted(unauth - PUBLIC_AND_INLINE_AUTH_ROUTES)
        stale = sorted(PUBLIC_AND_INLINE_AUTH_ROUTES - unauth)
        self.assertEqual(
            unexpected,
            [],
            "Live app.routes found unauthenticated routes not in PUBLIC_AND_INLINE_AUTH_ROUTES: "
            f"{unexpected}",
        )
        self.assertEqual(
            stale,
            [],
            f"Stale entries in PUBLIC_AND_INLINE_AUTH_ROUTES not matched in live app.routes: {stale}",
        )
