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


"""Changes to the site's look, records requests and forms are in the audit log, and staff can find them there."""

import pytest

from tests.support.payments import ok, sql
from tests.support.platform import PDF, picture


def entries(prefix):
    """(who, action, kind of thing, which one) of each entry, oldest first. Every entry must say what happened."""
    from app.db import pool

    with pool.connection() as conn:
        rows = conn.execute("SELECT actor_username, action, target_type, target_id, summary FROM core_audit_log "
                            "WHERE action LIKE %s ORDER BY id", (prefix + "%",)).fetchall()
    assert all(r[4] for r in rows)
    return [r[:4] for r in rows]


def test_changes_to_the_look_of_the_site(admin_client):
    image = {"file": ("p.png", picture(), "image/png")}
    ok(admin_client.put("/api/branding", json={"city_title": "Oakridge"}))
    ok(admin_client.put("/api/branding/home-text", json={"home_heading": "Welcome"}))
    ok(admin_client.post("/api/branding/logo", files=image))
    ok(admin_client.delete("/api/branding/logo"))
    ok(admin_client.post("/api/branding/hero", files=image))
    ok(admin_client.delete("/api/branding/hero"))
    prefs = ok(admin_client.get("/api/agendas/preferences"))
    ok(admin_client.put("/api/agendas/preferences", json=prefs))
    assert entries("branding.") + entries("agendas.preferences") == [
        ("admin", "branding.preferences_update", "preferences", "1"),
        ("admin", "branding.home_text_update", "preferences", "1"),
        ("admin", "branding.logo_upload", "preferences", "1"),
        ("admin", "branding.logo_uploaded", "agenda_preferences", "1"),
        ("admin", "branding.logo_delete", "preferences", "1"),
        ("admin", "branding.logo_deleted", "agenda_preferences", "1"),
        ("admin", "branding.hero_upload", "preferences", "1"),
        ("admin", "branding.hero_uploaded", "agenda_preferences", "1"),
        ("admin", "branding.hero_delete", "preferences", "1"),
        ("admin", "branding.hero_deleted", "agenda_preferences", "1"),
        ("admin", "agendas.preferences_update", "preferences", "1"),
    ]


def test_records_requests(admin_client, anon_client):
    url = "/api/records/requests"
    ok(anon_client.post(f"{url}/public", json={"requester_name": "Pat", "subject": "Minutes"}), 201)
    number = sql("SELECT max(id) FROM public_records_requests")[0]
    ok(admin_client.post(f"{url}/{number}/fulfillment-file", files={"file": ("a.pdf", PDF, "application/pdf")}))
    ok(admin_client.patch(f"{url}/{number}", json={"response_notes": "Ready"}))
    ok(admin_client.delete(f"{url}/{number}"))
    assert [e for e in entries("records.foia_") if e[0] == "admin"] == [
        ("admin", f"records.foia_{what}", "public_records_requests", str(number)) for what in ("upload", "update", "delete")]


def test_forms(admin_client):
    number = ok(admin_client.post("/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]
    ok(admin_client.patch(f"/api/forms/{number}", json={"title": "New survey"}))
    ok(admin_client.delete(f"/api/forms/{number}"))
    assert entries("form.") == [("admin", f"form.{what}", "city_forms", str(number)) for what in ("create", "update", "delete")]


@pytest.mark.parametrize("word", ["clerk-9", "lamp.replaced", "street_lamp", "LAMP-42", "bright"])
def test_the_log_can_be_searched_by_any_of_its_columns(admin_client, word):
    from app.audit import record_audit

    record_audit("clerk-9", "lamp.replaced", "street_lamp", "LAMP-42", "Now a bright one")
    found = ok(admin_client.get("/api/audit", params={"q": word.upper()}))["items"]
    assert [e["action"] for e in found] == ["lamp.replaced"]


def test_an_entry_is_dropped_with_the_change_it_describes(api_client):
    import psycopg
    from app.audit import record_audit
    from app.db import conninfo

    with psycopg.connect(conninfo()) as conn:  # nothing done on it yet
        record_audit("clerk-9", "lamp.replaced", "street_lamp", "LAMP-42", "Now a bright one", conn=conn)
        conn.rollback()
    assert entries("lamp.") == []
