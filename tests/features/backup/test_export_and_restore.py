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

"""Export and restore."""

from __future__ import annotations

import hashlib
import io
import json
import os
import unittest
import uuid
import zipfile
from contextlib import contextmanager, nullcontext
from unittest import mock
from unittest.mock import MagicMock, patch

import pytest
from app import migrations
from app.backup import archive, export, offsite, restore, tables
from app.db import pool
from tests.support.accounts import choose_own_password
from tests.support.rows import row as db_row
from tests.support.questions import agree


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


@pytest.mark.parametrize(
    "path",
    [
        "/api/backup/status",
        "/api/backup/readiness",
        "/api/backup/policy",
        "/api/backup/export",
        "/api/modules/admin",
        "/api/modules/admin/presets",
        "/api/audit",
        "/api/sla/rules",
        "/api/sla/alerts",
        "/api/integrations/email",
        "/api/integrations/google-cloud",
        "/api/integrations/notification-users?module_id=permits",
    ],
)
def test_admin_endpoints_reject_anon_and_applicant(anon_client, applicant_client, path):
    assert anon_client.get(path).status_code in (401, 403), f"anon should not access {path}"
    assert applicant_client.get(path).status_code == 403, f"applicant should get 403 on {path}"


def test_backup_readiness_policy_and_export_zip(admin_client):
    status_res = admin_client.get("/api/backup/status")
    assert status_res.status_code == 200

    readiness = admin_client.get("/api/backup/readiness")
    assert readiness.status_code == 200
    data = readiness.json()
    assert isinstance(data.get("checks"), list)
    assert len(data["checks"]) >= 1

    policy = admin_client.get("/api/backup/policy")
    assert policy.status_code == 200

    export_res = admin_client.get("/api/backup/export")
    assert export_res.status_code == 200
    assert export_res.content[:2] == b"PK", "Backup export should return a valid ZIP archive"


def test_modules_branding_audit_sla_integrations_reads(admin_client):
    for path in (
        "/api/modules",
        "/api/modules/admin",
        "/api/modules/admin/presets",
        "/api/branding",
        "/api/audit",
        "/api/sla/rules",
        "/api/sla/alerts",
        "/api/integrations/email",
        "/api/integrations/google-cloud",
        "/api/integrations/notification-users?module_id=permits",
    ):
        res = admin_client.get(path)
        assert res.status_code == 200, f"{path} failed: {res.status_code} {res.text}"


def test_backup_export_and_import_restores_all_stored_data(admin_client):  # noqa: PLR0915
    import io
    import json
    import zipfile

    from app.backup import get_export_tables

    # Enable all modules (including licensing & codification) and populate data across categories
    assert admin_client.post("/api/modules/admin/preset", json={"preset": "full"}).status_code == 200

    contractor_res = admin_client.post(
        "/api/permits/contractors",
        json={
            "license_number": "LIC-BACKUP-901",
            "business_name": "Backup Restore Builders LLC",
            "license_type": "General Contractor",
            "status": "active",
        },
    )
    assert contractor_res.status_code == 201, contractor_res.text

    comp_res = admin_client.post(
        "/api/permits/compliance-programs",
        json={
            "program_type": "Rental Housing",
            "property_address": "901 Backup Way",
            "owner_name": "Backup Owner",
            "unit_count": 4,
            "cycle_months": 12,
        },
    )
    assert comp_res.status_code == 201, comp_res.text
    comp_id = comp_res.json()["id"]

    agenda_res = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Backup Restore Agenda", "body": "City Council", "meeting_date": "2026-12-20"},
    )
    assert agenda_res.status_code == 201, agenda_res.text

    ch_res = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": "901", "title": "Backup Code Chapter", "is_published": True},
    )
    assert ch_res.status_code == 201, ch_res.text

    bill_res = admin_client.post(
        "/api/payments/bills",
        json={
            "reference_number": "UTIL-BACKUP-901",
            "bill_type": "utility",
            "payer_name": "Backup Payer",
            "amount_due": "$55.00",
        },
    )
    assert bill_res.status_code == 201, bill_res.text

    # Export full backup archive and verify every registered table is present in the ZIP
    export_res = admin_client.get("/api/backup/export")
    assert export_res.status_code == 200
    zip_bytes = export_res.content

    expected_table_names = {t for t, _, _, _ in get_export_tables()}
    assert "contractor_licenses" in expected_table_names
    assert "recurring_compliance_programs" in expected_table_names

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = set(zf.namelist())
        for tname in expected_table_names:
            assert f"data/{tname}.json" in names, f"Backup ZIP missing data/{tname}.json"
        contractors_in_zip = json.loads(zf.read("data/contractor_licenses.json").decode("utf-8"))
        assert any(c["license_number"] == "LIC-BACKUP-901" for c in contractors_in_zip)
        comp_in_zip = json.loads(zf.read("data/recurring_compliance_programs.json").decode("utf-8"))
        assert any(p["property_address"] == "901 Backup Way" for p in comp_in_zip)

    # Delete the test rows while full preset is active, then switch to starter preset
    # (which disables licensing & codification) to simulate a fresh minimal instance
    contractor_id = contractor_res.json()["id"]
    assert agree(admin_client, "DELETE", f"/api/permits/contractors/{contractor_id}").status_code == 200
    assert agree(admin_client, "DELETE", f"/api/permits/compliance-programs/{comp_id}").status_code == 200

    try:
        assert admin_client.post("/api/modules/admin/preset", json={"preset": "starter"}).status_code == 200

        # Restore from backup ZIP while licensing/codification are disabled on the target instance
        import_res = agree(
            admin_client, "POST", "/api/backup/import",
            files={"file": ("backup.zip", zip_bytes, "application/zip")},
        )
        assert import_res.status_code == 200, import_res.text
        imp_data = import_res.json()
        assert imp_data["status"] == "restored"
        assert "contractor_licenses" in imp_data["row_counts"]
        assert "recurring_compliance_programs" in imp_data["row_counts"]
    finally:
        admin_client.post("/api/modules/admin/preset", json={"preset": "full"})

    # Re-login because import_archive(include_users=True) truncates active sessions
    import os
    login_res = admin_client.post(
        "/api/login",
        json={
            "username": os.environ.get("DOCKETHALL_TEST_ADMIN_USER", "admin"),
            "password": os.environ.get("DOCKETHALL_TEST_ADMIN_PASS", "admin"),
        },
    )
    assert login_res.status_code == 200, login_res.text

    # Verify all data and module enablement were restored
    mods_res = admin_client.get("/api/modules/admin")
    assert mods_res.status_code == 200, mods_res.text
    mods = {m["id"]: m["enabled"] for m in mods_res.json()}
    assert mods["permits"] is True
    assert mods["codification"] is True

    contractors_after = admin_client.get("/api/permits/contractors").json()
    assert any(c["license_number"] == "LIC-BACKUP-901" for c in contractors_after)

    comp_after = admin_client.get("/api/permits/compliance-programs").json()
    assert any(p["property_address"] == "901 Backup Way" for p in comp_after)

    agendas_after = admin_client.get("/api/agendas").json()
    assert any(a["title"] == "Backup Restore Agenda" for a in agendas_after)

    chapters_after = admin_client.get("/api/codification/public").json()["chapters"]
    assert any(c["code_prefix"] == "901" for c in chapters_after)

    bills_after = admin_client.get("/api/payments/bills").json()
    assert any(b["reference_number"] == "UTIL-BACKUP-901" for b in bills_after)


def test_home_hidden_cards_branding_config(admin_client, anon_client):
    res = admin_client.put(
        "/api/branding",
        json={"city_title": "Test City", "home_hidden_cards": ["complaints", "records"]},
    )
    assert res.status_code == 200, res.text
    assert res.json()["home_hidden_cards"] == ["complaints", "records"]

    pub = anon_client.get("/api/branding")
    assert pub.status_code == 200
    assert pub.json()["home_hidden_cards"] == ["complaints", "records"]

    reset = admin_client.put("/api/branding", json={"city_title": "Test City", "home_hidden_cards": []})
    assert reset.status_code == 200
    assert reset.json()["home_hidden_cards"] == []


def test_hidden_home_cards_block_public_endpoints(admin_client, anon_client):
    """Unchecking a card in Public Home Page Service Cards blocks its public endpoints while keeping staff endpoints active."""
    r = admin_client.put(
        "/api/branding",
        json={"city_title": "Test City", "home_hidden_cards": ["complaints", "citations", "utilities", "transparency"]},
    )
    assert r.status_code == 200

    # Public complaint submission & log are blocked (404)
    sub = anon_client.post(
        "/api/complaints/public",
        json={"category": "Noise", "description": "Loud music", "location": "123 Main St"},
    )
    assert sub.status_code == 404
    assert anon_client.get("/api/complaints/public-log").status_code == 404

    # Public transparency snapshot & performance dashboard are blocked (404)
    assert anon_client.get("/api/public/transparency").status_code == 404
    assert anon_client.get("/api/public/performance").status_code == 404
    assert anon_client.get("/api/public/performance.csv").status_code == 404

    # Staff complaints endpoint remains available
    assert admin_client.get("/api/complaints").status_code == 200

    # Public citation contest & billing lookup are blocked (404)
    assert anon_client.post("/api/payments/public/bills/contest", json={"reference_number": "CIT-1", "reason": "Test"}).status_code == 404
    assert anon_client.get("/api/payments/bills/public-lookup?q=TEST").status_code == 404

    # Re-enabling restores public access
    reset = admin_client.put("/api/branding", json={"city_title": "Test City", "home_hidden_cards": []})
    assert reset.status_code == 200
    assert anon_client.get("/api/complaints/public-log").status_code == 200
    assert anon_client.get("/api/public/transparency").status_code == 200
    assert anon_client.get("/api/public/performance").status_code == 200
    assert anon_client.get("/api/public/performance.csv").status_code == 200


def test_demo_mode_guards_and_login(admin_client, anon_client, monkeypatch):
    """DEMO_MODE=true exposes demo_mode in branding, enables /api/demo-login, and blocks password/backup/payment mutations."""
    # Disabled by default
    assert anon_client.post("/api/demo-login", json={"role": "clerk"}).status_code == 404
    assert anon_client.get("/api/branding").json()["demo_mode"] is False

    monkeypatch.setenv("DEMO_MODE", "true")
    assert anon_client.get("/api/branding").json()["demo_mode"] is True

    # One-click demo login works
    dl = anon_client.post("/api/demo-login", json={"role": "clerk"})
    assert dl.status_code == 200
    assert dl.json()["username"] == "demo_clerk"

    # Inspector role is scoped to permits/complaints/licensing only
    insp = anon_client.post("/api/demo-login", json={"role": "inspector"})
    assert insp.status_code == 200
    me_insp = anon_client.get("/api/me").json()
    assert "permits.manage" in me_insp["permissions"]
    assert "complaints.manage" in me_insp["permissions"]
    assert "settings.manage" not in me_insp["permissions"]
    assert "agendas.manage" not in me_insp["permissions"]

    # Destructive / external actions are blocked
    assert admin_client.put("/api/backup/policy", json={"enabled": True}).status_code == 403
    assert admin_client.post("/api/payments/checkout", json={"item_type": "bill", "item_id": 1}).status_code == 403
    assert admin_client.post("/api/codification/import-urls", json={"items": []}).status_code == 403


def test_managed_hosting_locks_infra_for_city_admin_but_allows_platform_support(admin_client, anon_client, monkeypatch):
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", "host_support@dockethall.com")
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", "Sup3rS3cretSupport!")

    assert anon_client.get("/api/branding").json()["managed_hosting"] is True
    assert admin_client.get("/api/me").json()["is_platform_support"] is False

    # Regular city admin is blocked from modifying infrastructure integrations/offsite policy and full backup export
    assert admin_client.put("/api/integrations/email", json={"smtp_host": "smtp.example.com", "sender_email": "a@b.com"}).status_code == 403
    assert admin_client.put("/api/integrations/google-cloud", json={"project_id": "p", "enabled": True}).status_code == 403
    assert admin_client.put("/api/ai/config", json={"model": "gemini-3.8-flash"}).status_code == 403
    assert admin_client.put("/api/backup/policy", json={"enabled": True, "target_type": "local_s3"}).status_code == 403
    assert admin_client.get("/api/backup/export").status_code == 403

    # Platform support logs in via normal /api/login without existing in the city's users table
    login_res = anon_client.post(
        "/api/login",
        json={"username": "host_support@dockethall.com", "password": "Sup3rS3cretSupport!"},
    )
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["is_platform_support"] is True

    me = anon_client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["is_platform_support"] is True
    assert me.json()["role"] == "admin"

    # Platform support is not listed in city users table
    users = anon_client.get("/api/users").json()
    assert all(u["username"] != "host_support@dockethall.com" for u in users)

    # Platform support CAN update backup policy, email config, and export backup even in managed mode
    pol = anon_client.put("/api/backup/policy", json={"enabled": False, "target_type": "local_s3"})
    assert pol.status_code == 200, pol.text
    em = anon_client.put("/api/integrations/email", json={"smtp_host": "email-smtp.us-east-2.amazonaws.com", "smtp_port": 587, "sender_email": "noreply@dockethall.com", "enabled": False})
    assert em.status_code == 200, em.text
    assert anon_client.get("/api/backup/export").status_code == 200


def test_backup_covers_all_persistent_tables_and_columns(admin_client):
    """Every persistent table and column in Postgres must be covered by backup export/import."""
    from app.backup import get_export_tables
    from app.db import pool

    excluded_ephemeral = {
        "agenda_document_texts",  # the attachments are read again after a restore
        "agenda_packet_queue",  # a packet that is missing is made when somebody opens it
        "agenda_pdf_sizes",  # a size that is missing is noted when somebody opens the PDF
        "agenda_scan_queue",  # a scan that still waited is then found by its meeting and not by its words
        "core_outbox",  # waiting mail: restoring it would send old messages again
        "sessions",
        "personal_access_tokens",
        "core_help_feedback",  # anonymous counts, not city records
        "password_reset_tokens",
        "server_migrations",
        "platform_tenants",
        "revoked_platform_tokens",
        "email_verification_tokens",
        "ai_consumed_confirm_tokens",
        "oidc_states",
        "subscription_confirm_tokens",
        "rate_limit_hits",
        "login_lockout_state",
    }
    export_map = {t: set(cols) for t, cols, _, _ in get_export_tables()}

    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND is_generated = 'NEVER'  -- the database works the others out from the row
            ORDER BY table_name, ordinal_position
            """
        ).fetchall()

    db_cols: dict[str, set[str]] = {}
    for tname, cname in rows:
        if tname in excluded_ephemeral:
            continue
        db_cols.setdefault(tname, set()).add(cname)

    assert set(db_cols.keys()) == set(export_map.keys())
    for tname, cols in db_cols.items():
        assert cols == export_map[tname], f"Column mismatch on {tname}: db-backup={cols - export_map[tname]}, backup-db={export_map[tname] - cols}"


def test_backup_export_import_preserves_all_object_keys_and_watchers(admin_client):  # noqa: PLR0915
    """Backup export/import must preserve blog category/post images, uploaded agenda PDFs, and permit watchers."""
    import io
    import json
    import zipfile

    from app.storage import document_bucket, document_storage
    from app.db import pool

    storage = document_storage()
    bucket = document_bucket()
    files_to_seed = {
        "blog/cat-banner.png": b"cat-png-bytes",
        "blog/post-hero.jpg": b"post-jpg-bytes",
        "agendas/uploaded-packet.pdf": b"%PDF-packet-bytes",
        "agendas/uploaded-minutes.pdf": b"%PDF-minutes-bytes",
    }
    for key, raw in files_to_seed.items():
        storage.put_object(bucket, key, io.BytesIO(raw), length=len(raw), content_type="application/octet-stream")

    with pool.connection() as conn:
        cat_id = conn.execute(
            """
            INSERT INTO blog_categories (name, slug, description, image_key, image_filename)
            VALUES ('Parks', 'parks-backup-test', 'Parks news', 'blog/cat-banner.png', 'cat-banner.png')
            RETURNING id
            """
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO blog_posts (category_id, title, slug, lead_in, body, image_key, image_filename, is_published)
            VALUES (%s, 'Trail Opening', 'trail-opening-backup-test', 'New trail', 'Body text', 'blog/post-hero.jpg', 'post-hero.jpg', TRUE)
            """,
            (cat_id,),
        )
        conn.execute(
            """
            INSERT INTO agendas (title, body, uploaded_packet_key, uploaded_minutes_key)
            VALUES ('Backup Test Meeting', 'City Council', 'agendas/uploaded-packet.pdf', 'agendas/uploaded-minutes.pdf')
            """
        )

    export_res = admin_client.get("/api/backup/export")
    assert export_res.status_code == 200, export_res.text
    zip_bytes = export_res.content

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = set(zf.namelist())
        for key, expected_raw in files_to_seed.items():
            arc = f"files/{key}"
            assert arc in names, f"Missing {arc} in backup zip"
            assert zf.read(arc) == expected_raw

    # Delete seeded rows & objects, then restore from the exported zip
    with pool.connection() as conn:
        conn.execute("DELETE FROM blog_posts WHERE slug = 'trail-opening-backup-test'")
        conn.execute("DELETE FROM blog_categories WHERE slug = 'parks-backup-test'")
        conn.execute("DELETE FROM agendas WHERE title = 'Backup Test Meeting'")

    import_res = agree(
        admin_client, "POST", "/api/backup/import",
        files={"file": ("backup.zip", zip_bytes, "application/zip")},
    )
    assert import_res.status_code == 200, import_res.text
    assert import_res.json()["restored_files"] >= len(files_to_seed)

    with pool.connection() as conn:
        cat = conn.execute("SELECT image_key FROM blog_categories WHERE slug = 'parks-backup-test'").fetchone()
        post = conn.execute("SELECT image_key FROM blog_posts WHERE slug = 'trail-opening-backup-test'").fetchone()
        ag = conn.execute("SELECT uploaded_packet_key, uploaded_minutes_key FROM agendas WHERE title = 'Backup Test Meeting'").fetchone()
        assert cat and cat[0].endswith("blog/cat-banner.png")
        assert post and post[0].endswith("blog/post-hero.jpg")
        assert ag and ag[0].endswith("agendas/uploaded-packet.pdf") and ag[1].endswith("agendas/uploaded-minutes.pdf")

    # Full import truncates sessions when users.json is included; re-login before second import
    relogin = admin_client.post("/api/login", json={"username": "admin", "password": "admin"})
    assert relogin.status_code == 200, relogin.text

    # Verify restoring an archive without users.json skips orphaned permit_watchers safely
    import hashlib

    orphaned_watchers = json.dumps(
        [{"permit_id": 999999, "user_id": 999999, "added_by": "ghost", "created_at": "2026-01-01T00:00:00Z"}]
    ).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as src_zf, zipfile.ZipFile(buf, "w") as dst_zf:
        for item in src_zf.infolist():
            if item.filename == "data/users.json":
                continue
            if item.filename == "data/permit_watchers.json":
                dst_zf.writestr(item.filename, orphaned_watchers)
            elif item.filename == "manifest.json":
                manifest = json.loads(src_zf.read("manifest.json"))
                manifest["includes_users"] = False
                checksums = manifest.get("table_checksums") or {}
                checksums.pop("data/users.json", None)
                checksums["data/permit_watchers.json"] = hashlib.sha256(orphaned_watchers).hexdigest()
                manifest["table_checksums"] = checksums
                dst_zf.writestr(item.filename, json.dumps(manifest, indent=2))
            else:
                dst_zf.writestr(item.filename, src_zf.read(item.filename))
    no_users_res = agree(
        admin_client, "POST", "/api/backup/import",
        files={"file": ("no_users_backup.zip", buf.getvalue(), "application/zip")},
    )
    assert no_users_res.status_code == 200, no_users_res.text


def test_backup_export_includes_uploaded_minutes_pdf(admin_client):
    """Pre-made minutes PDFs are included in backup ZIP archives and database JSON."""
    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Backup Minutes Agenda", "body": "City Council", "meeting_date": "2026-11-15"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    sample_pdf = _buf.getvalue()
    up = agree(
        admin_client, "POST",
        f"/api/agendas/{aid}/minutes-pdf",
        files={"file": ("backup_minutes.pdf", sample_pdf, "application/pdf")},
        reason="Backup export test fixture",
    )
    assert up.status_code == 200

    export = admin_client.get("/api/backup/export")
    assert export.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(export.content))
    names = zf.namelist()
    agendas_json = json.loads(zf.read("data/agendas.json"))
    row = next(a for a in agendas_json if a["id"] == aid)
    assert row["uploaded_minutes_name"] == "backup_minutes.pdf"
    assert row["uploaded_minutes_key"]
    assert any(row["uploaded_minutes_key"] in n for n in names)


def test_backup_export_includes_generated_agenda_doc_source_sidecar(admin_client):
    """Generated agenda document .source.json sidecars are included in backup ZIP archives."""
    from tests.support.agendas import make_agenda

    ag = make_agenda(admin_client, "Backup Sidecar Agenda")
    aid = ag["id"]
    item_id = ag["items"][0]["id"]
    made = admin_client.post(
        f"/api/agendas/{aid}/items/{item_id}/generate-document",
        json={"doc_kind": "resolution", "doc_number": "2027-42", "title": "Backup Sidecar", "body": "Body text."},
    )
    assert made.status_code == 201, made.text
    doc = made.json()["items"][0]["documents"][0]
    sidecar = f"{doc['object_key']}.source.json"

    export = admin_client.get("/api/backup/export")
    assert export.status_code == 200
    with zipfile.ZipFile(io.BytesIO(export.content)) as zf:
        names = zf.namelist()
    assert f"files/{doc['object_key']}" in names
    assert f"files/{sidecar}" in names


def test_backup_export_import_roundtrip_and_demo_seed(admin_client):
    # Export full ZIP
    exp = admin_client.get("/api/backup/export")
    assert exp.status_code == 200
    assert exp.content[:2] == b"PK"

    # Re-import exported ZIP
    imp = agree(
        admin_client, "POST", "/api/backup/import",
        files={"file": ("backup.zip", exp.content, "application/zip")},
    )
    assert imp.status_code == 200, imp.text

    # Re-authenticate in case backup import replaced sessions table
    admin_client.post("/api/login", json={"username": "admin", "password": "admin"})

    # Seed demo data (idempotent)
    seed = admin_client.post("/api/backup/seed-demo")
    assert seed.status_code == 200, seed.text
    # A kind is missing when its examples could not be added, and 0 when the city already had some.
    assert set(seed.json()["seeded"]) == {"agendas", "bills", "blog_posts", "code_chapters"}


def test_backup_export_import_requires_admin_and_redacts_secrets(admin_client):
    # Create a non-admin clerk user with agendas.manage
    uname = f"clerk_{uuid.uuid4().hex[:8]}"
    u_res = admin_client.post(
        "/api/users",
        json={"username": uname, "role": "admin_staff", "email": f"{uname}@city.gov", "permissions": ["agendas.manage"]},
    )
    assert u_res.status_code == 201
    pw = u_res.json()["generated_password"]
    uid = u_res.json()["id"]

    try:
        from fastapi.testclient import TestClient

        clerk = TestClient(admin_client.app, headers={"X-Requested-With": "test"})
        choose_own_password(clerk, uname, pw)

        # Non-admin staff must be rejected (403) from backup export & import
        assert clerk.get("/api/backup/export").status_code == 403
        assert clerk.post(
            "/api/backup/import",
            files={"file": ("b.zip", b"not-a-zip", "application/zip")},
        ).status_code == 403

        # Admin export must redact core_integrations.api_key
        exp = admin_client.get("/api/backup/export")
        assert exp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(exp.content), "r") as zf:
            if "data/core_integrations.json" in zf.namelist():
                rows = json.loads(zf.read("data/core_integrations.json").decode("utf-8"))
                for row in rows:
                    assert row.get("api_key", "") == "", "Plaintext api_key leaked in backup export!"
    finally:
        admin_client.delete(f"/api/users/{uid}")


def test_backup_policy_requires_infra_admin_and_sanitizes_s3_errors(admin_client, monkeypatch):
    # In managed hosting, tenant admin cannot read host S3 backup policy
    monkeypatch.setenv("MANAGED_HOSTING", "1")
    res = admin_client.get("/api/backup/policy")
    assert res.status_code == 403
    monkeypatch.delenv("MANAGED_HOSTING", raising=False)

    # Offsite backup error persisted in config must not leak raw internal exception details
    def _boom(*_args, **_kwargs):
        raise RuntimeError("Could not connect to internal-minio.cluster.local:9000 with key AKIASECRET")

    monkeypatch.setattr(offsite, "_get_offsite_s3_client", _boom)
    monkeypatch.setattr(
        offsite,
        "load_backup_policy",
        lambda _conn: (
            {
                "enabled": True,
                "target_type": "local_s3",
                "s3_bucket": "backups",
                "s3_prefix": "backups/",
                "retain_backups_count": 5,
            },
            "secret",
        ),
    )
    with pytest.raises(RuntimeError):
        offsite.run_scheduled_offsite_backup(actor_username="admin", force=True)

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
        ).fetchone()
    err_saved = (row[0] or {}).get("last_offsite_error", "") if row else ""
    assert "internal-minio.cluster.local" not in err_saved
    assert "AKIASECRET" not in err_saved
    assert "Offsite backup failed" in err_saved


class ExportAndRestoreTests(unittest.TestCase):
    def test_strip_secret_config_keys_redacts_recursively(self):
        from app.backup.export import _strip_secret_config_keys

        cfg = {
            "smtp_host": "smtp.gmail.com",
            "client_id": "abc-123",
            "client_" + "secret": "v1",
            "webhook_" + "secret": "v2",
            "nested": {
                "api_" + "key": "v3",
                "access_" + "token": "v4",
                "safe_label": "ok",
            },
        }
        cleaned = _strip_secret_config_keys(cfg)
        self.assertEqual(cleaned["smtp_host"], "smtp.gmail.com")
        self.assertEqual(cleaned["client_id"], "abc-123")
        self.assertEqual(cleaned["client_" + "secret"], "")
        self.assertEqual(cleaned["webhook_" + "secret"], "")
        self.assertEqual(cleaned["nested"]["api_" + "key"], "")
        self.assertEqual(cleaned["nested"]["access_" + "token"], "")
        self.assertEqual(cleaned["nested"]["safe_label"], "ok")

    def test_bounded_zip_helpers_reject_oversized_decompressed_members(self):
        import io
        import zipfile

        from app.backup.zip_reading import read_zip_member_bounded, sha256_zip_member
        from app.refusals import Refusal

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("small.txt", b"hello")
            zf.writestr("large.txt", b"A" * 2048)
        buf.seek(0)

        with zipfile.ZipFile(buf, "r") as zf:
            self.assertEqual(read_zip_member_bounded(zf, "small.txt", 1024), b"hello")
            digest, size = sha256_zip_member(zf, "small.txt", max_bytes=1024)
            self.assertEqual(size, 5)
            self.assertEqual(len(digest), 64)

            with self.assertRaises(Refusal) as ctx1:
                read_zip_member_bounded(zf, "large.txt", 1024)
            self.assertEqual(ctx1.exception.status_code, 413)

            with self.assertRaises(Refusal) as ctx2:
                sha256_zip_member(zf, "large.txt", max_bytes=1024)
            self.assertEqual(ctx2.exception.status_code, 413)

    def test_backup_zip_includes_table_checksums_and_supports_excluding_users(self) -> None:
        from app.backup.export import build_backup_zip

        fake_conn = mock.MagicMock()
        fake_pool = mock.MagicMock()
        fake_pool.connection.return_value.__enter__.return_value = fake_conn

        with (
            mock.patch("app.backup.export.pool", fake_pool),
            mock.patch("app.backup.export._fetch_table", return_value=[]),
            mock.patch("app.backup.export.document_storage", return_value=mock.MagicMock()),
            mock.patch("app.backup.export.document_bucket", return_value="test-bucket"),
        ):
            zip_no_users = build_backup_zip(include_users=False, exported_by="admin")
            try:
                with zipfile.ZipFile(zip_no_users, "r") as zf:
                    names = set(zf.namelist())
                    self.assertNotIn("data/users.json", names)
                    manifest = json.loads(zf.read("manifest.json"))
                    self.assertIn("table_checksums", manifest)
                    self.assertFalse(manifest["includes_users"])
            finally:
                if os.path.exists(zip_no_users):
                    os.unlink(zip_no_users)

            zip_with_users = build_backup_zip(include_users=True, exported_by="admin")
            try:
                with zipfile.ZipFile(zip_with_users, "r") as zf:
                    names = set(zf.namelist())
                    self.assertIn("data/users.json", names)
                    manifest = json.loads(zf.read("manifest.json"))
                    self.assertIn("data/users.json", manifest["table_checksums"])
                    self.assertTrue(manifest["includes_users"])
                    readme = zf.read("README.txt").decode("utf-8")
                    self.assertIn("SECURITY WARNING", readme)
            finally:
                if os.path.exists(zip_with_users):
                    os.unlink(zip_with_users)

    def test_collect_referenced_keys_skips_undefined_table_and_fails_closed_on_other_errors(self):
        from app.backup import storage_admin
        from psycopg.errors import UndefinedTable

        class _FakeResult:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

            def fetchone(self):
                return self._rows[0] if self._rows else None

        class _FakeConn:
            def __init__(self, fail_unexpected: bool = False):
                self.tx_count = 0
                self.fail_unexpected = fail_unexpected

            def transaction(self):
                self.tx_count += 1
                return nullcontext()

            def execute(self, sql, params=None):
                if "permit_documents" in sql:
                    if self.fail_unexpected:
                        raise RuntimeError("transient connection failure")
                    raise UndefinedTable("relation permit_documents does not exist")
                if "agenda_documents" in sql:
                    return _FakeResult([db_row(key="agendas/item1.pdf", label="Item 1")])
                return _FakeResult([])

        conn_ok = _FakeConn(fail_unexpected=False)
        refs, _ = storage_admin._collect_referenced_keys(conn_ok)
        self.assertIn("agendas/item1.pdf", refs)
        self.assertGreaterEqual(conn_ok.tx_count, 4)

        conn_err = _FakeConn(fail_unexpected=True)
        with self.assertRaises(RuntimeError):
            storage_admin._collect_referenced_keys(conn_err)

    def test_import_archive_disables_imported_webhooks_and_integrations(self):
        buf = io.BytesIO()
        wh_rows = [{
            "id": 1, "name": "Hook", "target_url": "http://127.0.0.1:9000/hook",
            "secret": "s", "events": ["*"], "enabled": True,
            "created_by": "admin", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
        }]
        int_rows = [{
            "provider": "offsite_backup_policy", "enabled": True, "api_key": "",
            "project_id": "", "config": {"s3_endpoint": "http://169.254.169.254"},
            "validated_at": None, "last_status": "", "updated_by": "admin", "updated_at": "2026-01-01T00:00:00Z",
        }]
        recorded = [{"version": version, "name": "part of the tables"} for folded in migrations.FOLDED for version in folded.versions]
        archived = {"outbound_webhooks": wh_rows, "core_integrations": int_rows, "schema_migrations": recorded}
        table_checksums: dict[str, str] = {}
        with zipfile.ZipFile(buf, "w") as zf:
            for tname, _, _, _ in tables._CORE_TABLES:
                if tname == "users":
                    continue
                rows = archived.get(tname, [])
                payload = json.dumps(rows).encode()
                path = f"data/{tname}.json"
                zf.writestr(path, payload)
                table_checksums[path] = hashlib.sha256(payload).hexdigest()
            manifest = {
                "format": tables.BACKUP_FORMAT,
                "table_checksums": table_checksums,
                "file_checksums": {},
                "user_names": {},
            }
            zf.writestr("manifest.json", json.dumps(manifest))

        conn = _FakeConn([])

        @contextmanager
        def _fake_conn_ctx():
            yield conn

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        fake_file = MagicMock()
        fake_file.file.read = MagicMock(side_effect=[buf.getvalue(), b""])
        with (
            patch.object(archive, "require_not_demo_mode"),
            patch.object(archive, "ask_first"),
            patch.object(restore, "get_export_tables", return_value=tables._CORE_TABLES),
            patch.object(restore, "pool", fake_pool),
            patch.object(archive, "record_event"),
            patch.object(restore, "document_storage", return_value=MagicMock()),
            patch.object(restore, "document_bucket", return_value="bkt"),
        ):
            res = archive.import_archive(fake_file, {"username": "admin", "role": "admin"}, {})

        self.assertEqual(res["status"], "restored")
        inserts = [p for q, p in conn.executed if "INSERT INTO" in str(q) and p]
        int_insert = [p for p in inserts if p[0] == "offsite_backup_policy"][0]
        wh_insert = [p for p in inserts if len(p) > 5 and p[1] == "Hook"][0]
        # enabled is index 1 in core_integrations and index 5 in outbound_webhooks
        self.assertFalse(int_insert[1])
        self.assertFalse(wh_insert[5])

    def test_build_backup_zip_enforces_bidirectional_tenant_key_guard(self):
        fake_obj = MagicMock()
        fake_storage = MagicMock()
        fake_storage.get_object.return_value = fake_obj
        fake_storage.list_objects.return_value = []
        conn = _FakeConn([])

        @contextmanager
        def _fake_conn_ctx():
            yield conn

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        doc_rows = [
            {"id": 1, "agenda_item_id": 1, "position": 1, "title": "A", "filename": "a.pdf", "object_key": "tenants/oakdale/agendas/a.pdf"},
            {"id": 2, "agenda_item_id": 1, "position": 2, "title": "B", "filename": "secret.pdf", "object_key": "tenants/other/secret.pdf"},
            {"id": 3, "agenda_item_id": 1, "position": 3, "title": "C", "filename": "unprefixed.pdf", "object_key": "agendas/unprefixed.pdf"},
            {"id": 4, "agenda_item_id": 1, "position": 4, "title": "D", "filename": "escape.pdf", "object_key": "tenants/oakdale/../other/escape.pdf"},
            {"id": 5, "agenda_item_id": 1, "position": 5, "title": "E", "filename": "bad.pdf", "object_key": "tenants/oakdale/bad\\key.pdf"},
        ]
        with (
            patch.object(export, "pool", fake_pool),
            patch.object(export, "get_current_tenant_slug", return_value="oakdale"),
            patch.object(export, "document_storage", return_value=fake_storage),
            patch.object(export, "document_bucket", return_value="bkt"),
            patch.object(export, "get_export_tables", return_value=[("agenda_documents", ["id", "agenda_item_id", "position", "title", "filename", "object_key"], set(), True)]),
            patch.object(export, "_fetch_table", return_value=doc_rows),
            patch("app.storage.read_object_limited", return_value=b"%PDF-1.4"),
        ):
            tmp_path = export.build_backup_zip(include_users=False, exported_by="admin")

        try:
            self.assertEqual(
                [c.args for c in fake_storage.get_object.call_args_list],
                [("bkt", "tenants/oakdale/agendas/a.pdf"), ("bkt", "tenants/oakdale/agendas/a.pdf.source.json")],
            )
            with zipfile.ZipFile(tmp_path, "r") as zf:
                names = zf.namelist()
                manifest = json.loads(zf.read("manifest.json"))
            self.assertIn("files/tenants/oakdale/agendas/a.pdf", names)
            self.assertNotIn("files/tenants/other/secret.pdf", names)
            self.assertEqual(len(manifest["warnings"]), 4)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
