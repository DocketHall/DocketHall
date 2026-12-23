"""Each HTTP middleware on its own, without the database."""

import asyncio

from app import metrics
from app.middleware import csrf, demo_mode, request_log, tenant
from fastapi import Request
from fastapi.responses import JSONResponse


def _request(method="GET", path="/api/x", **headers):
    raw = [(name.replace("_", "-").encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "method": method, "path": path, "headers": raw, "query_string": b"",
                    "client": ("127.0.0.1", 1), "server": ("testserver", 80), "scheme": "http"})


def _run(middleware, request, status=200):
    async def call_next(_request):
        return JSONResponse(status_code=status, content={})

    return asyncio.run(middleware(request, call_next))


def test_the_demo_refuses_infrastructure_changes_only(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    guard = demo_mode.demo_mode_infra_guard_middleware
    assert _run(guard, _request("POST", "/api/users")).status_code == 403
    assert _run(guard, _request("GET", "/api/users")).status_code == 200
    assert _run(guard, _request("POST", "/api/notices")).status_code == 200


def test_another_sites_change_is_refused(monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "")
    monkeypatch.setenv("MULTI_TENANT", "false")
    monkeypatch.setattr(csrf.auth_config, "COOKIE_SECURE", False)
    check = csrf.origin_csrf_middleware
    assert _run(check, _request("POST", host="city.example", origin="http://other.example")).status_code == 403
    assert _run(check, _request("POST", host="city.example", origin="http://city.example")).status_code == 200
    assert _run(check, _request("POST", "/api/payments/webhook", origin="http://other.example")).status_code == 200


def test_an_answer_gets_a_request_id_and_security_headers_and_is_counted(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    metrics.take_requests()
    response = _run(request_log.observability_and_rate_limit_middleware, _request(x_request_id="abc-1"))
    assert response.headers["X-Request-ID"] == "abc-1"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    counted = metrics.take_requests()
    assert (counted["count"], counted["server_errors"]) == (1, 0)
    assert metrics.take_requests()["count"] == 0


def test_an_unknown_city_is_not_found(monkeypatch):
    monkeypatch.setattr(tenant.tenancy, "resolve_tenant_for_request", lambda *_: None)
    assert _run(tenant.tenant_middleware, _request()).status_code == 404
    assert _run(tenant.tenant_middleware, _request(path="/api/health")).status_code == 200
