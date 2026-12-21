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

"""Layer 3: Multi-tenant platform routes, schema/storage isolation, and audit log tests."""

import os
import uuid

from fastapi.testclient import TestClient

from app import main, tenancy
from app.db import raw_connection


def test_platform_tenants_requires_auth(anon_client, applicant_client):
    assert anon_client.get("/api/platform/tenants").status_code in (401, 403, 404, 503)
    assert applicant_client.get("/api/platform/tenants").status_code in (401, 403, 404, 503)


def test_unknown_tenant_header_handled_cleanly(anon_client):
    res = anon_client.get("/api/modules/public", headers={"X-Tenant-Slug": "nonexistent_city_99999"})
    if os.environ.get("MULTI_TENANT", "").strip().lower() == "true":
        assert res.status_code == 404
    else:
        assert res.status_code == 200


def test_multi_tenant_city_a_cannot_read_city_b_data_or_files_and_writes_are_audited(monkeypatch):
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

        assert client_a.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200
        assert client_b.post("/api/login", json={"username": "admin", "password": "admin"}).status_code == 200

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
        cat_b = client_b.get("/api/permits/public/catalog").json()
        use_b = cat_b["uses"][0]
        use_b_id = use_b["id"]
        type_b_id = use_b.get("permit_type_id") or cat_b["types"][0]["id"]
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
        assert suffix not in a_summaries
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
