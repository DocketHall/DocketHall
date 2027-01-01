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


"""Calendar events, contacts, FAQs, forms, city code and records requests changed through the assistant."""

import json

import pytest

from tests.support.assistant import agreed, done, refused, sql

pytestmark = pytest.mark.usefixtures("admin_client")


def audited(action):
    return sql("SELECT target_id FROM core_audit_log WHERE action = %s AND actor_username = 'admin'", action)


@pytest.fixture()
def contact():
    return done("create_directory_entry", name="Pat Clerk", email="pat@example.com")["entry_id"]


@pytest.fixture()
def form():
    return sql("INSERT INTO city_forms (slug, title, is_public) VALUES ('pool', 'Pool pass', FALSE) RETURNING id")[0][0]


def test_calendar_events_can_be_changed_and_deleted():
    event = done("create_calendar_event", title="Parade", event_date="2027-07-04")["event_id"]
    assert done("update_calendar_event", event_id=event, title="Big parade", event_date="2027-07-05")["event_date"] == "2027-07-05"
    assert "No fields" in refused("update_calendar_event", event_id=event)
    assert [e["title"] for e in done("list_calendar_events", query="parade", from_date="2027-07-05")["events"]] == ["Big parade"]
    assert done("list_calendar_events", from_date="2027-07-06")["events"] == []
    agreed("delete_calendar_event", event_id=event)
    assert audited("calendar.event_deleted") == [(str(event),)]
    assert "not found" in refused("delete_calendar_event", event_id=event)
    assert "not found" in refused("update_calendar_event", event_id=event, title="x")


def test_contacts_can_be_changed_by_name(contact):
    assert done("update_directory_entry", name_match="pat clerk", phone="555-0100", is_public=True)["entry_id"] == contact
    assert sql("SELECT phone, email, is_public FROM city_directory_entries WHERE id = %s", contact) == [("555-0100", "pat@example.com", True)]
    assert audited("directory.contact_update") == [(str(contact),)]
    assert "No fields" in refused("update_directory_entry", entry_id=contact)
    assert "not found" in refused("update_directory_entry", name_match="Nobody", phone="911")


@pytest.mark.parametrize("email", ["not-an-email", "pat@example.com\r\nBcc: all@example.com"])
def test_contacts_need_a_valid_email(contact, email):
    assert "email" in refused("create_directory_entry", name="Sam", email=email).lower()
    assert "email" in refused("update_directory_entry", entry_id=contact, email=email).lower()
    assert sql("SELECT name FROM city_directory_entries WHERE email = %s OR name = 'Sam'", email) == []


def test_faqs_can_be_changed_and_searched():
    faq = done("create_faq", question="When is pickup?", answer="Monday")["faq_id"]
    assert audited("directory.faq_create") == [(str(faq),)]
    agreed("update_faq", faq_id=faq, answer="Tuesday", is_public=True)
    assert audited("directory.faq_update") == [(str(faq),)]
    assert [(f["answer"], f["is_public"]) for f in done("list_faqs", search="pickup")["faqs"]] == [("Tuesday", True)]
    assert "not found" in refused("update_faq", faq_id=999999, answer="x")


def test_forms_can_be_changed(form):
    agreed("update_form", slug="pool", title="Pool passes", closes_at="2027-09-01", is_public=True,
         forward_emails="clerk@example.com", fields=[{"key": "name", "label": "Name", "type": "text"}])
    title, closes, public, forward, fields = sql(
        "SELECT title, closes_at::text, is_public, forward_emails, fields FROM city_forms WHERE id = %s", form)[0]
    assert (title, closes, public, forward) == ("Pool passes", "2027-09-01", True, "clerk@example.com")
    assert [f["label"] for f in fields] == ["Name"]
    assert audited("form.update") == [(str(form),)]


@pytest.mark.parametrize("change", [{"forward_emails": "not-an-email"}, {"closes_at": "next week"}])
def test_forms_refuse_a_bad_address_or_date(form, change):
    refused("update_form", form_id=form, title="Changed", **change)
    assert sql("SELECT title FROM city_forms WHERE id = %s", form) == [("Pool pass",)]
    assert "form_id or slug" in refused("update_form", title="x")
    assert "not found" in refused("update_form", slug="nothing", title="x")


def test_a_code_section_number_used_twice_needs_the_id():
    ids = []
    for prefix, number in (("Ch 1", "1.01"), ("Ch 2", "2.01")):
        chapter = done("create_code_chapter", code_prefix=prefix, title="T")["chapter_id"]
        ids.append(done("create_code_section", chapter_id=chapter, section_number=number, title="T", body="Old")["section_id"])
    # A new number must be free, but sections saved before that rule may still share one.
    sql("UPDATE code_sections SET section_number = '1.01' WHERE id = %s", ids[1])
    assert "Multiple code sections match" in refused("update_code_section", section_number="1.01", body="New")
    done("update_code_section", section_id=ids[0], body="New")
    assert sql("SELECT body FROM code_sections WHERE id = ANY(%s) ORDER BY id", ids) == [("New",), ("Old",)]
    assert sql("SELECT new_body FROM code_revisions WHERE section_id = %s ORDER BY id DESC LIMIT 1", ids[0]) == [("New",)]


def test_switching_a_module_is_checked_and_audited():
    assert "Module not found" in refused("toggle_module", module_id="casino", enabled=True)
    assert sql("SELECT 1 FROM core_modules WHERE module_id = 'casino'") == []
    done("toggle_module", module_id="gallery", enabled=False)
    done("toggle_module", module_id="gallery")
    assert sql("SELECT enabled FROM core_modules WHERE module_id = 'gallery'") == [(True,)]
    assert audited("module.disabled") == audited("module.enabled") == [("gallery",)]


def test_branding_and_alert_reach_the_public_site(anon_client):
    done("update_branding", city_title="City of Oakridge", footer_text=" ")
    done("update_urgent_alert", enabled=True, message="Boil water")
    shown = json.dumps(anon_client.get("/api/branding").json())
    assert "City of Oakridge" in shown and "Boil water" in shown
    assert refused("update_urgent_alert", enabled=True, message=" ") .startswith("Write an alert message")
    done("update_urgent_alert", enabled=False, message="Boil water")
    assert "Boil water" not in json.dumps(anon_client.get("/api/branding").json())


def test_branding_changes_where_meetings_are_held():
    done("update_branding", city_title="City of Oakridge", meeting_location="Council Chambers", meeting_time="19:00")
    assert sql("SELECT meeting_location, meeting_time FROM agenda_preferences")[0] == ("Council Chambers", "19:00")
    assert sql("SELECT city_title FROM site_settings")[0][0] == "City of Oakridge"


def test_a_records_request_keeps_its_fee_estimate():
    sql("INSERT INTO public_records_requests (request_number, requester_name, subject) VALUES ('PRR-1', 'Pat', 'Budget')")
    assert "Invalid" in refused("update_foia_request", request_number="PRR-1", status="lost")
    done("update_foia_request", request_number="PRR-1", status="In_Review", fee_estimate="$12.00")
    done("update_foia_request", request_number="PRR-1", assigned_to="clerk")
    assert sql("SELECT status, fee_estimate_cents, assigned_to FROM public_records_requests") == [("in_review", 1200, "clerk")]
    assert "not found" in refused("update_foia_request", request_number="PRR-2", status="ready")


def test_the_number_of_results_is_limited():
    for n in range(35):
        sql("INSERT INTO city_faqs (question, answer) VALUES (%s, 'a')", f"Q{n}")
        sql("INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, '1 Main')", f"P{n}")
    for limit, count in ((500, 30), (-4, 1)):
        assert len(done("list_faqs", limit=limit)["faqs"]) == count
        assert len(done("list_parcels", limit=limit)["parcels"]) == count
