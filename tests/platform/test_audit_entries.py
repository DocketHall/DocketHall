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
from tests.support.questions import agree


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
    assert entries("branding.") + entries("agenda.preferences") == [
        ("admin", "branding.preferences_update", "preferences", "1"),
        ("admin", "branding.home_text_update", "preferences", "1"),
        ("admin", "branding.logo_upload", "preferences", "1"),
        ("admin", "branding.logo_delete", "preferences", "1"),
        ("admin", "branding.hero_upload", "preferences", "1"),
        ("admin", "branding.hero_delete", "preferences", "1"),
        ("admin", "agenda.preferences_update", "preferences", "1"),
    ]


def test_records_requests(admin_client, anon_client):
    url = "/api/records/requests"
    ok(anon_client.post(f"{url}/public", json={"requester_name": "Pat", "subject": "Minutes"}), 201)
    number = sql("SELECT max(id) FROM public_records_requests")[0]
    ok(agree(admin_client, "POST", f"{url}/{number}/fulfillment-file", files={"file": ("a.pdf", PDF, "application/pdf")}))
    ok(admin_client.patch(f"{url}/{number}", json={"response_notes": "Ready"}))
    ok(agree(admin_client, "DELETE", f"{url}/{number}"))
    assert [e for e in entries("records.foia_") if e[0] == "admin"] == [
        ("admin", f"records.foia_{what}", "public_records_requests", str(number)) for what in ("upload", "update", "delete")]


def test_forms(admin_client):
    number = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]
    ok(admin_client.patch(f"/api/forms/{number}", json={"title": "New survey"}))
    ok(agree(admin_client, "DELETE", f"/api/forms/{number}"))
    assert entries("form.") == [("admin", f"form.{what}", "city_forms", str(number)) for what in ("create", "update", "delete")]


@pytest.mark.parametrize("word", ["clerk-9", "lamp.replaced", "street_lamp", "LAMP-42", "bright"])
def test_the_log_can_be_searched_by_any_of_its_columns(admin_client, word):
    from app.audit import record_event

    record_event("clerk-9", "lamp.replaced", "street_lamp", "LAMP-42", "Now a bright one")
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


def test_older_entries_are_listed_under_the_names_in_use_now(admin_client):
    for action, kind, number in (("faq.updated", "directory_faq", "1"), ("directory.faq_update", "city_faqs", "2"),
                                 ("complaint.updated", "complaints", "3"), ("ai.create_notice", "public_notices", "4")):
        sql("INSERT INTO core_audit_log (actor_username, action, target_type, target_id) VALUES ('pat', %s, %s, %s)", action, kind, number)

    def listed(**query):
        return [(i["action"], i["target_type"], i["target_id"]) for i in ok(admin_client.get("/api/audit", params=query))["items"]]

    assert listed(target_type="city_faqs") == [("directory.faq_update", "city_faqs", "2"), ("directory.faq_update", "city_faqs", "1")]
    assert listed(target_type="complaints") == [("complaints.updated", "complaints", "3")]
    assert listed(target_type="city_notices") == [("ai.create_notice", "city_notices", "4")]
    assert "directory_faq" not in ok(admin_client.get("/api/audit"))["target_types"]


def test_a_contact_the_assistant_adds_is_filed_with_those_added_on_the_screen(admin_client):
    from app.ai_assistant.executor import execute_tool

    contact = {"name": "Pat Lee", "title": "Clerk"}
    ok(admin_client.post("/api/directory/contacts", json=contact), 201)
    done, _ = execute_tool("create_directory_entry", contact, ok(admin_client.get("/api/me")))
    assert done["ok"], done
    assert {kind for _, action, kind, _ in entries("") if "contact" in action} == {"city_directory_entries"}


def test_a_payment_is_filed_with_what_was_paid(admin_client):
    from app.audit import record_event

    record_event("stripe", "payment.bill_paid", "bill", "7", "Paid")
    record_event("stripe", "payment.spot_order_paid", "spot_order", "8", "Paid")
    assert [e[2:] for e in entries("payment.")] == [("municipal_bills", "7"), ("spot_orders", "8")]
