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


"""Rules that the screens applied and the assistant once did not. Each tool now calls what the screen's route calls."""

from datetime import date
import re

import pytest

from tests.support.agendas import get_agenda, make_agenda
from tests.support.assistant import ADMIN, act, agreed, done, refused, run, sql, staff
from tests.support.days import day
from tests.support.mail import collect, to
from tests.support.outbox import deliver
from tests.support.payments import make_permit
from tests.support.questions import agree

pytestmark = pytest.mark.usefixtures("admin_client")


def logged(action):
    return [target for (target,) in sql("SELECT target_id FROM core_audit_log WHERE action = %s ORDER BY id", action)]


# ------------------------------------------------------------------ the public site


def test_a_public_question_needs_an_answer():
    draft = done("create_faq", question="When is pickup?", answer="")["faq_id"]
    assert "Write an answer" in refused("create_faq", question="Where?", answer="", is_public=True)
    assert "Write an answer" in refused("update_faq", faq_id=draft, is_public=True)
    assert sql("SELECT id, is_public FROM city_faqs") == [(draft, False)]
    assert logged("directory.faq_create") == [str(draft)]


def test_a_public_page_needs_content_and_gets_the_same_address_as_on_the_screen(admin_client):
    title = "Rules for clearing snow and ice from every sidewalk and driveway in the city"
    assert "Write the page's content" in refused("create_page", title=title, body="", is_public=True)
    page = done("create_page", title=title, body="Shovel by noon.")
    assert logged("pages.create") == [str(page["page_id"])]
    sql("DELETE FROM city_pages WHERE id = %s", page["page_id"])
    assert admin_client.post("/api/pages", json={"title": title}).status_code == 400
    assert agree(admin_client, "POST", "/api/pages", json={"title": title, "body": "x"}).json()["slug"] == page["slug"]


def test_publishing_an_empty_page_is_refused_and_editing_a_draft_is_not():
    page = done("create_page", title="Snow rules", body="")["page_id"]
    assert done("update_page", page_id=page, summary="Soon")["is_public"] is False
    assert "Write the page's content" in refused("update_page", page_id=page, is_public=True)
    assert "Publish the page" in refused("update_page", page_id=page, body="Plow", is_public=True)
    assert agreed("update_page", page_id=page, body="Plow", is_public=True)["is_public"] is True


def test_a_form_without_questions_is_not_published():
    form = sql("INSERT INTO city_forms (slug, title, is_public) VALUES ('pool', 'Pool pass', FALSE) RETURNING id")[0][0]
    assert refused("update_form", form_id=form, is_public=True)
    assert sql("SELECT is_public FROM city_forms") == [(False,)]
    question = {"key": "age", "label": "Age", "type": "text"}
    assert "Publish the form" in refused("update_form", slug="pool", fields=[question], is_public=True)
    agreed("update_form", slug="pool", fields=[question], is_public=True, closes_at="2027-05-01")
    assert sql("SELECT is_public, closes_at::text FROM city_forms") == [(True, "2027-05-01")]
    done("update_form", form_id=form, closes_at="")
    assert sql("SELECT closes_at FROM city_forms") == [(None,)]


def test_an_event_does_not_end_before_it_starts_and_has_a_title(admin_client):
    made = admin_client.post("/api/calendar/events", json={
        "title": "Parade", "event_date": "2027-07-04", "start_time": "10:00", "end_time": "12:00",
    }).json()["id"]
    assert "ends before it starts" in refused("update_calendar_event", event_id=made, start_time="13:00")
    assert refused("update_calendar_event", event_id=made, title="  ")
    assert refused("create_calendar_event", title=" ", event_date="2027-07-04")
    assert sql("SELECT title, start_time FROM calendar_events") == [("Parade", "10:00")]
    assert logged("calendar.event_created") == [str(made)]


def test_contacts_are_logged_and_one_name_for_two_people_is_refused():
    first, second = (done("create_directory_entry", name=name)["entry_id"] for name in ("Pat Clerk", "Lee Mayor"))
    assert logged("directory.contact_create") == [str(first), str(second)]
    assert done("update_directory_entry", name_match="lee mayor", phone="555-0100")["entry_id"] == second
    done("create_directory_entry", name="pat clerk")
    assert "Several" in refused("update_directory_entry", name_match="Pat Clerk", phone="555-0100")


def test_the_alert_needs_a_message_and_is_logged():
    assert "Write an alert message" in refused("update_urgent_alert", enabled=True, message=" ")
    done("update_urgent_alert", enabled=True, message="Boil water")
    done("update_urgent_alert", enabled=False)
    assert sql("SELECT alert_enabled, alert_message FROM site_settings") == [(False, "")]
    assert len(logged("branding.preferences_update")) == 2


# ------------------------------------------------------------------ agendas


def test_a_todo_that_recurs_opens_again_for_its_next_date(admin_client):
    monthly = admin_client.post("/api/agendas/backlog", json={
        "title": "Pay the audit", "target_date": day(-1), "recurrence": "monthly",
    }).json()[0]["id"]
    once = done("create_todo", title="Buy flags", due_date=day(3))["todo_id"]
    again = done("update_todo", todo_id=monthly, todo_status="Done")
    assert again["todo_status"] == "open"
    assert again["due_date"] > day(0)
    finished = done("update_todo", todo_id=once, todo_status="done")
    assert (finished["todo_status"], finished["due_date"]) == ("done", day(3))
    assert sql("SELECT id, completed_at IS NOT NULL FROM agenda_items ORDER BY id") == [(monthly, False), (once, True)]
    done("update_todo", todo_id=once, title="Buy big flags")
    assert sql("SELECT completed_at IS NOT NULL FROM agenda_items WHERE id = %s", once) == [(True,)]
    done("update_todo", todo_id=once, todo_status="in_progress")
    assert sql("SELECT completed_at FROM agenda_items WHERE id = %s", once) == [(None,)]


def test_the_card_says_when_a_todo_is_due_next_only_if_it_opened_again(admin_client):
    monthly, plain = (
        admin_client.post("/api/agendas/backlog", json={"title": title, "target_date": day(1), "recurrence": how}).json()
        for title, how in (("Audit", "monthly"), ("Flags", "none"))
    )
    ids = {row["title"]: row["id"] for row in [*monthly, *plain]}

    def said(title, **changes):
        return act("update_todo", {"todo_id": ids[title], **changes}, ADMIN)[1]["summary"]

    assert said("Audit", assigned_to="sam") == "Updated todo 'Audit' (open)"
    assert said("Audit", todo_status="in_progress") == "Updated todo 'Audit' (in progress)"
    assert said("Audit", todo_status="done").startswith("Updated todo 'Audit' (open, next due ")
    assert said("Flags", todo_status="done") == "Updated todo 'Flags' (done)"


def test_a_new_agenda_starts_at_the_citys_time_and_its_log_says_who_made_it(admin_client):
    from app.ai_assistant.proposals import resolve_action

    assert admin_client.put("/api/agendas/preferences", json={"meeting_time": "7:15 PM"}).status_code == 200
    asked = {"title": "Regular", "meeting_date": "2027-01-12"}
    assert resolve_action("create_agenda", asked, [])[0]["meeting_time"] == "7:15 PM"
    assert resolve_action("create_agenda", {**asked, "meeting_time": "5:00 PM"}, [])[0]["meeting_time"] == "5:00 PM"
    made = done("create_agenda", **asked)
    assert made["meeting_time"] == "7:15 PM"
    agenda = get_agenda(admin_client, made["agenda_id"])
    assert [e["action"] for e in agenda["activity_log"]] == ["created"]
    assert sql("SELECT created_by FROM agendas") == [(1,)]
    assert logged("agenda.created") == [str(made["agenda_id"])]


def test_deleting_an_item_with_documents_asks_as_on_the_screen(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    item = agenda["items"][0]["id"]
    done("add_agenda_item_attachment", agenda_id=agenda["id"], title="Memo", content="Numbers")
    asked = run("delete_agenda_item", agenda_id=agenda["id"], item_id=item)["question"]
    assert asked["title"] == "Delete the item “Budget”?"
    assert "Its documents go too." in asked["because"]
    agreed("delete_agenda_item", agenda_id=agenda["id"], item_id=item)
    assert logged("agenda.item_deleted") == [str(item)]


def test_an_archived_item_keeps_its_files_and_the_day_of_its_meeting(admin_client):
    agenda = make_agenda(admin_client, "Contract", "Parade", meeting_date="2027-01-12")
    first, second = (item["id"] for item in agenda["items"])
    done("add_agenda_item_attachment", agenda_id=agenda["id"], item_id=first, title="Signed", content="Agreed")
    done("add_agenda_item_attachment", agenda_id=agenda["id"], item_id=second, title="Route", content="Main St")
    kept = done("archive_item_to_records", agenda_id=agenda["id"], item_id=first)
    assert (kept["copied_files"], kept["is_public"]) == (1, False)
    assert sql("SELECT effective_date FROM repository_documents WHERE id = %s", kept["doc_id"]) == [(date(2027, 1, 12),)]
    assert logged("agenda.archived_to_records") == [str(agenda["id"])]


def test_a_proposal_for_a_day_that_passed_is_refused():
    assert "has passed" in refused("propose_agenda_item", title="Benches", target_date=day(-1))
    proposal = done("propose_agenda_item", title="Benches", target_date=day(0))["submission_id"]
    assert "has passed" in refused("update_council_submission", submission_id=proposal, target_date=day(-1))
    done("update_council_submission", submission_id=proposal, target_date="")
    assert sql("SELECT target_date FROM council_submissions") == [(None,)]


def test_a_proposal_is_emailed_to_the_one_who_made_it(monkeypatch):
    sent = collect(monkeypatch)
    sql("UPDATE users SET email = 'member@example.com' WHERE id = 1")
    done("propose_agenda_item", title="Benches")
    deliver()
    assert ["Benches" in mail["subject"] for mail in to(sent, "member@example.com")] == [True]


@pytest.mark.parametrize(("waiting", "taken"), [(24, True), (25, False)])
def test_one_person_has_at_most_25_proposals_waiting(waiting, taken):
    sql(
        "INSERT INTO council_submissions (submitted_by, submitted_username, title, status) "
        "SELECT 1, 'admin', 'Item ' || n, 'pending' FROM generate_series(1, %s) n", waiting,
    )
    sql("INSERT INTO council_submissions (submitted_by, submitted_username, title, status) VALUES (1, 'admin', 'Old', 'declined')")
    assert run("propose_agenda_item", title="Benches")["ok"] is taken


def test_a_permit_put_on_an_agenda_is_logged_and_a_final_agenda_refuses_it(admin_client):
    permit, agenda = make_permit(admin_client, admin_client), make_agenda(admin_client)["id"]
    done("push_permit_to_agenda", permit_number=permit["permit_number"], agenda_id=agenda)
    assert logged("permits.pushed_to_agenda") == [str(permit["id"])]
    sql("UPDATE agendas SET finalized_at = now() WHERE id = %s", agenda)
    assert "published" in refused("push_permit_to_agenda", permit_number=permit["permit_number"], agenda_id=agenda)
    assert logged("permits.pushed_to_agenda") == [str(permit["id"])]


# ------------------------------------------------------------------ bills, facilities and settings


@pytest.mark.parametrize(("tool", "prefix"), [("create_citation", "CIT"), ("create_utility_bill", "UTIL")])
def test_a_bill_gets_the_same_kind_of_number_as_on_the_screen(tool, prefix):
    made = done(tool, payer_name="Pat Doe", service_address="9 Oak St", description="Parking", amount_due="1,234.50")
    bill, cents = sql("SELECT id, amount_due_cents FROM municipal_bills")[0]
    assert re.fullmatch(rf"{prefix}-{bill:05d}-[0-9A-F]{{8}}", made["reference_number"])
    assert (cents, made["amount_due"]) == (123450, "$1,234.50")
    assert logged("bill.created") == [str(bill)]


def test_a_new_facility_is_logged_and_refuses_a_name_that_is_taken():
    made = done("create_facility", name="Pavilion", hourly_fee="25", capacity="60")["facility_id"]
    assert "already exists" in refused("create_facility", name="PAVILION")
    assert "whole number" in refused("create_facility", name="Barn", capacity="many")
    assert logged("calendar.facility_create") == [str(made)]
    assert sql("SELECT name, daily_fee_cents, hourly_fee_cents, is_active FROM reservable_facilities WHERE id = %s", made) == [("Pavilion", 0, 2500, True)]


def test_a_new_meeting_place_is_logged_as_on_the_settings_screen():
    done("update_branding", city_title="Oakridge", meeting_location="Town Hall")
    assert len(logged("agenda.preferences_update")) == len(logged("branding.preferences_update")) == 1
    done("update_branding", footer_text="Open 9 to 5")
    assert len(logged("agenda.preferences_update")) == 1


def test_an_account_that_is_switched_off_loses_its_waiting_links():
    for user, name in ((71, "pat"), (72, "lee")):
        sql("INSERT INTO users (id, username, email, password_hash, role) VALUES (%s, %s, %s, 'x', 'non_admin_staff')", user, name, f"{name}@example.com")
        sql(
            "INSERT INTO email_verification_tokens (user_id, token_hash, email, expires_at) VALUES (%s, %s, 'new@example.com', now() + interval '1 day')",
            user, name,
        )
    done("update_user_role", username="pat", is_active=False)
    assert sql("SELECT user_id FROM email_verification_tokens") == [(72,)]
    assert "role" in refused("update_user_role", username="lee", role="mayor")
    assert refused("update_user_role", username="lee") == "No fields to update"


def test_a_payment_says_whether_a_receipt_was_sent():
    done("create_citation", payer_name="Pat Doe", description="Parking", amount_due="50")
    number = sql("SELECT reference_number FROM municipal_bills")[0][0]
    assert "told" in done("record_bill_payment", reference_number=number, amount_paid="20")


def test_only_the_owner_or_an_agenda_manager_changes_a_proposal():
    proposal = done("propose_agenda_item", title="Benches")["submission_id"]
    stranger = {**staff("agendas.submit"), "id": 55}
    assert "your own" in refused("update_council_submission", stranger, submission_id=proposal, title="Mine")
    assert done("update_council_submission", ADMIN, submission_id=proposal, title="More benches")["title"] == "More benches"
