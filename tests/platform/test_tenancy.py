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

"""Tenancy."""

from __future__ import annotations

import pytest

import os
import unittest
import uuid
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock
from unittest.mock import MagicMock, patch

import psycopg
from app import db as db_mod
from app import mail
from app import main, tenancy
from app.db import raw_connection
from app.mail import get_app_base_url
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request
from tests.support.payments import sql
from tests.support.platform import another_city
from tests.support.rows import row

class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


def test_get_app_base_url_respects_allowed_hosts(monkeypatch):
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.setenv("ALLOWED_HOSTS", "portal.city.gov,*.dockethall.com")

    evil_req = Request(
        {
            "type": "http",
            "scheme": "https",
            "path": "/",
            "headers": [(b"host", b"evil.attacker.com"), (b"origin", b"https://evil.attacker.com")],
        }
    )
    assert get_app_base_url(evil_req, require_configured=False) == "http://localhost:8080"

    ok_req = Request(
        {
            "type": "http",
            "scheme": "https",
            "path": "/",
            "headers": [(b"host", b"oak.dockethall.com"), (b"origin", b"https://oak.dockethall.com")],
        }
    )
    assert get_app_base_url(ok_req, require_configured=False) == "https://oak.dockethall.com"


def test_db_pool_and_statement_timeouts():
    from app import db

    ci = db.conninfo()
    assert "statement_timeout=30000" in ci
    assert db._raw_pool.timeout == 10.0


def test_unconfigured_base_url_ignores_request_origin(admin_client, anon_client, monkeypatch):
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.delenv("CODIFICATION_ALLOWED_PDF_HOSTS", raising=False)

    ch = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": f"SEC-{uuid.uuid4().hex[:6]}", "title": "Base URL Test", "is_published": True},
    )
    assert ch.status_code == 201, ch.text
    ch_id = ch.json()["id"]
    try:
        ext_host = "ext.dockethall.test"
        sec = admin_client.post(
            "/api/codification/sections",
            json={
                "chapter_id": ch_id,
                "section_number": "1.1",
                "title": "External Source",
                "body": "",
                "source_pdf_url": f"https://{ext_host}/code.pdf",
                "is_published": True,
            },
        )
        assert sec.status_code == 201, sec.text
        sec_id = sec.json()["id"]
        pdf_res = anon_client.get(
            f"/api/codification/sections/{sec_id}/pdf",
            headers={"Origin": f"https://{ext_host}"},
            follow_redirects=False,
        )
        assert pdf_res.status_code == 200
        assert pdf_res.headers.get("content-type", "").startswith("application/pdf")
    finally:
        admin_client.delete(f"/api/codification/chapters/{ch_id}")

    spoof_host = "spoof.dockethall.test"
    card_res = anon_client.get("/api/public/share-card?path=/", headers={"Origin": f"https://{spoof_host}"})
    assert card_res.status_code == 200
    assert spoof_host not in card_res.text

    rss_res = anon_client.get("/api/blog/rss.xml", headers={"Origin": f"https://{spoof_host}"})
    assert rss_res.status_code == 200
    assert spoof_host not in rss_res.text


def test_platform_tenants_requires_auth(anon_client, applicant_client):
    assert anon_client.get("/api/platform/tenants").status_code in (401, 403, 404, 503)
    assert applicant_client.get("/api/platform/tenants").status_code in (401, 403, 404, 503)


def test_only_the_platform_token_opens_the_list_of_cities(anon_client, monkeypatch):
    with another_city(monkeypatch):
        def listed(**headers):
            return anon_client.get("/api/platform/tenants", headers=headers).status_code

        assert listed(**{"X-Platform-Token": "token"}) == 200
        for wrong in ({}, {"X-Platform-Token": ""}, {"X-Platform-Token": "toke"}, {"X-Platform-Token": "another"}):
            assert listed(**wrong) == 403, wrong
        monkeypatch.delenv("PLATFORM_ADMIN_TOKEN")
        monkeypatch.delenv("PLATFORM_ADMIN_TOKEN_FILE", raising=False)
        assert listed() == listed(**{"X-Platform-Token": "token"}) == 503


def test_a_city_cannot_be_made_twice(anon_client, monkeypatch):
    with another_city(monkeypatch):
        again = anon_client.post("/api/platform/tenants", headers={"X-Platform-Token": "token"}, json={"slug": "oakridge"})
        assert (again.status_code, again.json()["detail"]) == (409, "Tenant 'oakridge' already exists")


def test_a_save_that_fails_at_the_end_is_reported(api_client):
    """Some rules are only checked when the work is saved, and so is a lost connection only found then."""
    sql("CREATE SCHEMA broken")
    sql("CREATE TABLE broken.once (n INT UNIQUE DEFERRABLE INITIALLY DEFERRED)")
    for city in (("default", "public"), ("oak", "tenant_oak")):
        with tenancy.tenant_context(*city), pytest.raises(psycopg.errors.UniqueViolation):
            with db_mod.pool.connection() as conn:
                conn.execute("INSERT INTO broken.once VALUES (1), (1)")
    assert sql("SELECT count(*) FROM broken.once") == (0,)


def test_unknown_tenant_header_handled_cleanly(anon_client):
    res = anon_client.get("/api/modules/public", headers={"X-Tenant-Slug": "nonexistent_city_99999"})
    if os.environ.get("MULTI_TENANT", "").strip().lower() == "true":
        assert res.status_code == 404
    else:
        assert res.status_code == 200


@pytest.mark.usefixtures("api_client")
def test_multi_tenant_city_a_cannot_read_city_b_data_or_files_and_writes_are_audited(monkeypatch):  # noqa: PLR0915
    """Verify schema-per-tenant isolation for records, permits, SeaweedFS keys, agendas, and audit logs."""
    token = "test-platform-token-isolation"
    monkeypatch.setenv("MULTI_TENANT", "true")
    monkeypatch.setenv("ALLOW_TENANT_HEADER", "true")
    monkeypatch.setenv("PLATFORM_ADMIN_TOKEN", token)

    suffix = uuid.uuid4().hex[:6]
    slug_a = f"citya_{suffix}"
    slug_b = f"cityb_{suffix}"
    schema_a = f"tenant_{slug_a}"
    schema_b = f"tenant_{slug_b}"
    import io

    from pypdf import PdfWriter

    _pdf_buf = io.BytesIO()
    _pdf_w = PdfWriter()
    _pdf_w.add_blank_page(width=612, height=792)
    _pdf_w.write(_pdf_buf)
    sample_pdf = _pdf_buf.getvalue()

    # Ensure public.platform_tenants exists before provisioning
    with raw_connection() as conn:
        conn.execute(tenancy.SCHEMA)

    try:
        plat = TestClient(main.app, headers={"X-Requested-With": "test"})
        ra = plat.post(
            "/api/platform/tenants",
            headers={"X-Platform-Token": token},
            json={"slug": slug_a, "display_name": "City A"},
        )
        assert ra.status_code == 201, ra.text
        rb = plat.post(
            "/api/platform/tenants",
            headers={"X-Platform-Token": token},
            json={"slug": slug_b, "display_name": "City B"},
        )
        assert rb.status_code == 201, rb.text

        # Verify SeaweedFS object key isolation per tenant
        with tenancy.tenant_context(slug_a, schema_a):
            key_a = tenancy.tenant_object_key("records/1/secret.pdf")
        with tenancy.tenant_context(slug_b, schema_b):
            key_b = tenancy.tenant_object_key("records/1/secret.pdf")
        assert key_a.startswith(f"tenants/{slug_a}/")
        assert key_b.startswith(f"tenants/{slug_b}/")
        assert key_a != key_b

        # Separate clients for City A and City B
        client_a = TestClient(main.app, headers={"X-Tenant-Slug": slug_a, "X-Requested-With": "test"})
        client_b = TestClient(main.app, headers={"X-Tenant-Slug": slug_b, "X-Requested-With": "test"})
        pub_a = TestClient(main.app, headers={"X-Tenant-Slug": slug_a, "X-Requested-With": "test"})

        assert client_a.post("/api/login", json={"username": "admin", "password": ra.json()["initial_admin_password"]}).status_code == 200
        assert client_b.post("/api/login", json={"username": "admin", "password": rb.json()["initial_admin_password"]}).status_code == 200

        # City B creates a public record + uploads a PDF
        rec_b = client_b.post(
            "/api/records",
            json={
                "title": f"City B Confidential Contract {suffix}",
                "category": "Contract",
                "doc_number": f"CB-{suffix}",
                "is_public": True,
            },
        )
        assert rec_b.status_code == 201, rec_b.text
        rec_b_id = rec_b.json()["id"]
        file_b = client_b.post(
            f"/api/records/{rec_b_id}/files",
            files={"file": ("city_b_contract.pdf", sample_pdf, "application/pdf")},
            data={"override_reason": "Multi-tenant isolation test fixture"},
        )
        assert file_b.status_code == 201, file_b.text
        file_b_id = file_b.json()["files"][0]["id"]
        with raw_connection() as conn:
            obj_row = conn.execute(
                f"SELECT object_key FROM {schema_b}.repository_files WHERE id = %s",
                (file_b_id,),
            ).fetchone()
        assert obj_row is not None and f"tenants/{slug_b}/" in obj_row[0]

        # City B creates a permit
        type_b = client_b.post("/api/permits/admin/types", json={"name": "City B Permit"})
        assert type_b.status_code == 201, type_b.text
        type_b_id = type_b.json()["id"]
        use_b = client_b.post("/api/permits/admin/uses", json={"permit_type_id": type_b_id, "name": "City B Use"})
        assert use_b.status_code == 201, use_b.text
        use_b_id = use_b.json()["id"]
        perm_b = client_b.post(
            "/api/permits",
            json={
                "permit_type_id": type_b_id,
                "permit_use_id": use_b_id,
                "property_address": "999 City B Ave",
                "applicant_name": "City B Resident",
                "project_description": "City B private permit",
                "accepted_terms": True,
            },
        )
        assert perm_b.status_code == 201, perm_b.text
        perm_b_id = perm_b.json()["id"]

        # City B creates and finalizes an agenda
        ag_b = client_b.post(
            "/api/agendas",
            json={"title": f"City B Council {suffix}", "body": "City Council", "meeting_date": "2026-12-30"},
        )
        assert ag_b.status_code == 201, ag_b.text
        ag_b_id = ag_b.json()["id"]
        assert client_b.patch(f"/api/agendas/{ag_b_id}", json={"status": "Finalized Agendas"}).status_code == 200

        # City A clerk & public user MUST NOT see City B's records, files, permits, or agendas
        def _as_list(payload, *keys):
            if isinstance(payload, list):
                return payload
            if isinstance(payload, dict):
                for k in keys:
                    if isinstance(payload.get(k), list):
                        return payload[k]
            return []

        recs_a = _as_list(client_a.get("/api/records").json(), "records", "items")
        assert not any(r["id"] == rec_b_id and suffix in r["title"] for r in recs_a)
        pub_recs_a = _as_list(pub_a.get("/api/records/public").json(), "records", "items")
        assert not any(suffix in r["title"] for r in pub_recs_a)
        assert pub_a.get(f"/api/records/public/files/{file_b_id}/download").status_code == 404

        perms_a = _as_list(client_a.get("/api/permits").json(), "permits", "items")
        assert not any(p["id"] == perm_b_id and p.get("property_address") == "999 City B Ave" for p in perms_a)
        assert client_a.get(f"/api/permits/{perm_b_id}").status_code in (403, 404)

        ags_a = _as_list(client_a.get("/api/agendas").json(), "agendas", "items")
        assert not any(suffix in a["title"] for a in ags_a)
        pub_ags_a = _as_list(pub_a.get("/api/agendas/public").json(), "agendas", "items")
        assert not any(suffix in a["title"] for a in pub_ags_a)

        # Verify write actions in City B wrote audit log entries in City B and NOT in City A
        audit_b = _as_list(client_b.get("/api/audit?limit=50").json(), "entries", "logs", "items")
        audit_a = _as_list(client_a.get("/api/audit?limit=50").json(), "entries", "logs", "items")
        b_actions = {e["action"] for e in audit_b}
        a_summaries = " ".join(e.get("summary", "") for e in audit_a)
        assert "agenda.finalized" in b_actions
        assert slug_b not in a_summaries and "City B" not in a_summaries
    finally:
        with raw_connection() as conn:
            conn.execute(f"DROP SCHEMA IF EXISTS {schema_a} CASCADE")
            conn.execute(f"DROP SCHEMA IF EXISTS {schema_b} CASCADE")
            conn.execute("DELETE FROM public.platform_tenants WHERE slug IN (%s, %s)", (slug_a, slug_b))


def test_public_schema_pool_commits_and_rolls_back_cleanly(api_client):
    """Verify _TenantAwarePool commits and rolls back on the default (public) schema just like tenant schemas."""
    from app.db import pool

    marker = f"pool_tx_test_{uuid.uuid4().hex[:8]}"
    with tenancy.tenant_context("default", "public"):
        # Uncommitted write inside pool.connection() must be committed on clean exit
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO core_audit_log (actor_username, action, target_type, target_id, summary) "
                "VALUES ('test', 'pool.test_commit', 'test', %s, %s)",
                (marker, marker),
            )
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT summary FROM core_audit_log WHERE target_id = %s",
                (marker,),
            ).fetchone()
            assert row is not None and row[0] == marker

        # Failed statement / exception must roll back and not poison the pooled connection
        try:
            with pool.connection() as conn:
                conn.execute("SELECT * FROM nonexistent_table_for_pool_tx_test")
        except Exception:
            pass

        with pool.connection() as conn:
            assert conn.execute("SELECT 1").fetchone()[0] == 1
            conn.execute("DELETE FROM core_audit_log WHERE target_id = %s", (marker,))


class TenancyTests(unittest.TestCase):
    def test_strip_tenant_prefix_rejects_backslash_and_control_chars(self):
        from app.tenancy import strip_tenant_prefix

        self.assertEqual(strip_tenant_prefix("tenants/acme/doc.pdf"), "doc.pdf")
        with self.assertRaises(ValueError):
            strip_tenant_prefix("tenants/acme\\doc.pdf")
        with self.assertRaises(ValueError):
            strip_tenant_prefix("tenants/acme/doc\x00.pdf")
        with self.assertRaises(ValueError):
            strip_tenant_prefix("tenants/acme/doc\n.pdf")

    def test_validate_tenant_key_rejects_backslash_double_slash_and_control_chars(self):
        from app.backup.storage_admin import _validate_tenant_key
        from fastapi import HTTPException

        with mock.patch("app.backup.storage_admin.get_current_tenant_slug", return_value="default"):
            self.assertEqual(_validate_tenant_key("agendas/2026/packet.pdf"), "agendas/2026/packet.pdf")
            for bad in (
                "",
                "agendas\\secret.pdf",
                "agendas//packet.pdf",
                "agendas/foo\x00bar.pdf",
                "agendas/foo\nbar.pdf",
                "agendas/foo\x7fbar.pdf",
                "agendas/../secrets.pdf",
            ):
                with self.assertRaises(HTTPException) as ctx:
                    _validate_tenant_key(bad)
                self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for key {bad!r}")

    def test_multi_tenant_rejects_empty_host(self):
        from app.tenancy import resolve_tenant_for_request

        with mock.patch.dict(os.environ, {"MULTI_TENANT": "true", "ALLOW_TENANT_HEADER": "false"}, clear=False):
            self.assertIsNone(resolve_tenant_for_request("", ""))
            self.assertIsNone(resolve_tenant_for_request("   ", ""))

    def test_tenant_storage_blocks_traversal_and_control_chars(self):
        from app.storage import TenantStorage, _validate_safe_object_path

        for bad in ("../tenants/other/file.pdf", "a/../../b", "dir\\file.pdf", "bad\x00key"):
            with self.assertRaises(ValueError):
                TenantStorage._scope_key(bad)
            with self.assertRaises(ValueError):
                TenantStorage._scope_prefix(bad)

        # Empty prefix is allowed for listing
        self.assertEqual(_validate_safe_object_path("", allow_empty=True), "")
        self.assertIsInstance(TenantStorage._scope_prefix(""), str)

    def test_tenant_pool_closes_conn_when_search_path_reset_fails(self):
        fake_conn = MagicMock()
        fake_conn.autocommit = True

        def _exec(stmt, *args, **kwargs):
            if "SET search_path TO public" in str(stmt):
                raise RuntimeError("connection broken")

        fake_conn.execute.side_effect = _exec

        fake_cm = MagicMock()
        fake_cm.__enter__.return_value = fake_conn
        fake_cm.__exit__.return_value = False

        with patch.object(db_mod, "_raw_pool", MagicMock(connection=MagicMock(return_value=fake_cm))):
            with patch("app.db.get_current_tenant_schema", return_value="tenant_a"):
                with patch.object(db_mod.logger, "warning") as mock_warn:
                    with db_mod.pool.connection() as conn:
                        self.assertIs(conn, fake_conn)
                    fake_conn.close.assert_called_once()
                    mock_warn.assert_called_once()

    def test_get_app_base_url_delegates_in_multitenant_mode(self) -> None:
        with (
            patch.dict(os.environ, {"MULTI_TENANT": "true", "APP_BASE_URL": "https://platform.example.com"}, clear=False),
            patch("app.tenancy.resolve_tenant_base_url", return_value="https://oakridge.example.com"),
        ):
            self.assertEqual(mail.get_app_base_url(), "https://oakridge.example.com")

    def test_is_allowed_host_and_get_app_base_url_fail_closed(self):
        from app.mail import _is_allowed_host, get_app_base_url

        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(_is_allowed_host("evil.example.com"))
            req = SimpleNamespace(
                headers={"host": "evil.example.com", "origin": "https://evil.example.com"},
                url=SimpleNamespace(scheme="https"),
            )
            self.assertEqual(get_app_base_url(req), "")

    def test_tenant_object_key_blocks_cross_tenant_and_traversal_on_default(self):
        with patch.object(tenancy, "get_current_tenant_slug", return_value="default"):
            self.assertEqual(tenancy.tenant_object_key("agendas/doc.pdf"), "agendas/doc.pdf")
            for bad in (
                "tenants/oakdale/doc.pdf",
                "/tenants/other/secret.pdf",
                "agendas/../secret.pdf",
                "agendas\\secret.pdf",
                "agendas/bad\x00.pdf",
            ):
                with self.assertRaises(ValueError):
                    tenancy.tenant_object_key(bad)

        with patch.object(tenancy, "get_current_tenant_slug", return_value="oakdale"):
            self.assertEqual(tenancy.tenant_object_key("agendas/doc.pdf"), "tenants/oakdale/agendas/doc.pdf")
            for bad in ("agendas/../secret.pdf", "agendas\\secret.pdf", "agendas/bad\n.pdf"):
                with self.assertRaises(ValueError):
                    tenancy.tenant_object_key(bad)

    def test_resolve_tenant_blocks_localhost_in_managed_hosting(self):
        conn = _FakeConn([None])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(tenancy, "is_multi_tenant", return_value=True),
            patch.object(tenancy, "raw_connection", _ctx),
            patch("app.tenancy.is_managed_hosting", return_value=True),
        ):
            self.assertIsNone(tenancy.resolve_tenant_for_request("localhost:8080"))
            self.assertIsNone(tenancy.resolve_tenant_for_request("127.0.0.1:8080"))

        conn_dev = _FakeConn([None, [row(slug="default", schema_name="public")]])

        @contextmanager
        def _ctx_dev():
            yield conn_dev

        with (
            patch.object(tenancy, "is_multi_tenant", return_value=True),
            patch.object(tenancy, "raw_connection", _ctx_dev),
            patch("app.tenancy.is_managed_hosting", return_value=False),
        ):
            self.assertEqual(tenancy.resolve_tenant_for_request("localhost:8080"), ("default", "public"))

    def test_create_tenant_provisions_before_marking_active(self):
        events: list[str] = []

        class _TrackingConn(_FakeConn):
            def execute(self, query, params=None):
                q = str(query)
                if "INSERT INTO public.platform_tenants" in q:
                    events.append("insert_provisioning")
                    self.assert_provisioning = "'provisioning'" in q
                elif "UPDATE public.platform_tenants SET status = 'active'" in q:
                    events.append("mark_active")
                return super().execute(query, params)

        conn1 = _TrackingConn([None, None])  # slug exists? None; INSERT; CREATE SCHEMA
        conn2 = _TrackingConn([])            # site_settings
        conn3 = _TrackingConn([])            # UPDATE status = 'active'
        conns = [conn1, conn3]

        @contextmanager
        def _ctx():
            yield conns.pop(0)

        @contextmanager
        def _pool_ctx():
            yield conn2

        def _boot(slug, schema):
            events.append("bootstrap")

        with (
            patch.object(tenancy, "raw_connection", _ctx),
            patch.object(tenancy.pool, "connection", _pool_ctx),
            patch.object(tenancy, "_bootstrap_schema_cb", _boot),
            patch.object(tenancy, "record_audit"),
        ):
            res = tenancy.create_tenant(tenancy.TenantCreateIn(slug="oakdale", display_name="Oakdale"))

        self.assertEqual(res["status"], "active")
        self.assertTrue(getattr(conn1, "assert_provisioning", False))
        self.assertEqual(events, ["insert_provisioning", "bootstrap", "mark_active"])

    def test_slug_validation_and_schema_naming(self):
        self.assertEqual(tenancy.validate_tenant_slug("oakridge-village"), "oakridge_village")
        self.assertEqual(tenancy.schema_for_slug("default"), "public")
        self.assertEqual(tenancy.schema_for_slug("oakridge_village"), "tenant_oakridge_village")
        for bad in ("", "a", "default", "public", "1bad", "bad;drop"):
            with self.assertRaises(HTTPException):
                tenancy.validate_tenant_slug(bad)

    def test_tenant_object_key_and_strip(self):
        self.assertEqual(tenancy.tenant_object_key("agendas/1/file.pdf"), "agendas/1/file.pdf")
        with tenancy.tenant_context("northfield", "tenant_northfield"):
            self.assertEqual(
                tenancy.tenant_object_key("agendas/1/file.pdf"),
                "tenants/northfield/agendas/1/file.pdf",
            )
            self.assertEqual(
                tenancy.strip_tenant_prefix("tenants/northfield/agendas/1/file.pdf"),
                "agendas/1/file.pdf",
            )
        self.assertEqual(tenancy.get_current_tenant_slug(), "default")

    def test_get_app_base_url_priority(self):
        prev = os.environ.pop("APP_BASE_URL", None)
        prev_hosts = os.environ.get("ALLOWED_HOSTS")
        try:
            os.environ["ALLOWED_HOSTS"] = "city.example.gov"
            req = SimpleNamespace(
                headers={"origin": "https://city.example.gov/"},
                url=SimpleNamespace(scheme="http"),
            )
            self.assertEqual(get_app_base_url(req), "")
            self.assertEqual(get_app_base_url(req, require_configured=False), "https://city.example.gov")
            os.environ["APP_BASE_URL"] = "https://override.example.gov/"
            self.assertEqual(get_app_base_url(req), "https://override.example.gov")
        finally:
            if prev is None:
                os.environ.pop("APP_BASE_URL", None)
            else:
                os.environ["APP_BASE_URL"] = prev
            if prev_hosts is None:
                os.environ.pop("ALLOWED_HOSTS", None)
            else:
                os.environ["ALLOWED_HOSTS"] = prev_hosts


class Tenancy2Tests(unittest.TestCase):
    def test_validate_custom_domain_accepts_valid_and_rejects_malformed(self):
        validate = tenancy._validate_custom_domain
        self.assertEqual(validate(""), "")
        self.assertEqual(validate("   "), "")
        self.assertEqual(validate("city.example.gov"), "city.example.gov")
        self.assertEqual(validate("  Portal.Example-City.gov  "), "portal.example-city.gov")

        invalid_inputs = [
            "https://city.example.gov",
            "city.example.gov/admin",
            "city.example.gov:8443",
            "a.example.gov,b.example.gov",
            "city.example.gov\r\nX-Injected: 1",
            "city example.gov",
            "localhost",
            "-bad.example.gov",
            "bad-.example.gov",
            "a..b.gov",
            ("a" * 60 + ".") * 5 + "gov",
        ]
        for bad in invalid_inputs:
            with self.subTest(bad=bad):
                with self.assertRaises(HTTPException) as ctx:
                    validate(bad)
                self.assertEqual(ctx.exception.status_code, 400)
