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
"""What a clerk does around a meeting: what is missing, starting the next one, late items and cancelling."""

import datetime as dt
import io

import pytest
from PIL import Image

from app.modules.agendas.next_meeting import same_weekday_next_month
from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda
from tests.support.complaints import audits, staff
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree


def _picture():
    out = io.BytesIO()
    Image.new("RGB", (4, 4)).save(out, "PNG")
    return out.getvalue()


PNG = _picture()


@pytest.fixture()
def clerk(api_app):
    """May do everything with agendas, but is not an administrator."""
    return staff(api_app, "agendas.manage")


def ready(client, agenda):
    return ok(client.get(f"/api/agendas/{agenda['id']}/readiness"))


def add_late(client, agenda, title="Emergency repair", **fields):
    return agree(client, "POST", f"/api/agendas/{agenda['id']}/late-items", reason="The main broke today", json={"title": title, **fields})


def upload(client, agenda_id, item_id, name="memo.txt", data=b"Text", kind="text/plain", **fields):
    return client.post(f"/api/agendas/{agenda_id}/items/{item_id}/documents", files={"file": (name, data, kind)}, data=fields)


def suggestion(client, body="City Council"):
    return ok(client.get("/api/agendas/next-meeting", params={"body": body}))


# ------------------------------------------------------------------ what is missing


def test_everything_that_is_missing_is_named_at_once(clerk):
    agenda = make_agenda(clerk, "Paving", "Parks")
    paving, parks = agenda["items"]
    sql("UPDATE agendas SET meeting_date = NULL, media_url = 'https://example.com/v', media_type = 'video' WHERE id = %s", agenda["id"])
    for item in (paving, parks):
        sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
            "VALUES (%s, 1, 'Photo', 'photo.png', 'image/png', 1, 'x', 'x')", item["id"])
    found = ready(clerk, agenda)
    assert [(p["fix"], p["item_id"]) for p in found["problems"]] == [
        ("date", None), ("item", paving["id"]), ("item", parks["id"]), ("recording", None)]
    assert found["post_by"] is None and found["late"] is False


def test_a_pdf_that_fails_the_checks_is_named_only_under_the_strict_rule(clerk, admin_client):
    agenda = make_agenda(clerk, "Paving")
    item = agenda["items"][0]["id"]
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, accessibility_ok) "
        "VALUES (%s, 1, 'Plan', 'plan.pdf', 'application/pdf', 1, 'x', 'x', FALSE)", item)
    assert [(p["fix"], p["item_id"]) for p in ready(clerk, agenda)["problems"]] == [("item", item)]
    sql("UPDATE agendas SET uploaded_packet_key = 'x' WHERE id = %s", agenda["id"])
    assert ready(clerk, agenda)["problems"] == []


def test_the_deadline_is_the_notice_period_before_the_meeting(clerk):
    agenda = make_agenda(clerk, "Paving", meeting_time="18:30")
    found = ready(clerk, agenda)
    deadline = dt.datetime.fromisoformat(found["post_by"])
    assert deadline.date() == dt.date.fromisoformat(agenda["meeting_date"]) - dt.timedelta(days=3)
    assert (deadline.hour, deadline.minute, found["notice_hours"], found["late"]) == (18, 30, 72, False)
    assert found["problems"] == found["notes"] == []
    listed = {a["id"]: a["post_by"] for a in ok(clerk.get("/api/agendas"))}
    assert listed[agenda["id"]] == found["post_by"]
    finalize(clerk, agenda["id"])
    assert {a["id"]: a["post_by"] for a in ok(clerk.get("/api/agendas"))}[agenda["id"]] is None


def test_a_deadline_that_has_passed_is_late_and_no_items_is_only_a_note(clerk):
    found = ready(clerk, make_agenda(clerk, meeting_date=day(1)))
    assert found["late"] is True and found["problems"] == [] and found["notes"] == ["This agenda has no items yet."]


# ------------------------------------------------------------------ the next meeting


@pytest.mark.parametrize(("was", "then"), [
    ("2027-01-12", "2027-02-09"), ("2026-12-08", "2027-01-12"), ("2027-03-31", "2027-04-28"), ("2027-06-29", "2027-07-27"),
])
def test_the_next_meeting_is_on_the_same_weekday_of_the_month(was, then):
    assert str(same_weekday_next_month(dt.date.fromisoformat(was))) == then


def test_a_board_without_a_published_meeting_has_nothing_to_go_by(clerk):
    make_agenda(clerk, "Paving", body="Parks Committee")
    assert suggestion(clerk, "Parks Committee") == {"last": None}


def test_the_next_agenda_starts_with_the_items_that_come_back(clerk):
    first = make_agenda(clerk, "Call to Order", "Sewer update", "Paving bid", title="Regular Meeting", meeting_date=day(-40))
    last = make_agenda(clerk, "Call to Order", "Sewer update", "Dog park", title=f"Regular Meeting {day(20)}", meeting_date=day(20), meeting_time="18:30")
    for agenda in (first, last):
        finalize(clerk, agenda["id"])
    found = suggestion(clerk)
    then = str(same_weekday_next_month(dt.date.fromisoformat(day(20))))
    assert (found["title"], found["meeting_date"], found["meeting_time"], found["draft"]) == (f"Regular Meeting {then}", then, "18:30", None)
    assert [(i["title"], i["standing"]) for i in found["items"]] == [("Call to Order", True), ("Sewer update", True), ("Dog park", False)]
    made = ok(clerk.post("/api/agendas/next-meeting", json={
        "body": "City Council", "title": found["title"], "meeting_date": then, "meeting_time": "18:30",
        "item_ids": [i["id"] for i in found["items"] if i["standing"]]}), 201)
    assert [(i["position"], i["title"], i["section"]) for i in made["items"]] == [(1, "Call to Order", "New Business"), (2, "Sewer update", "New Business")]
    assert made["finalized_at"] is None and made["id"] not in (first["id"], last["id"])


def test_an_empty_agenda_that_is_there_is_filled(clerk):
    last = make_agenda(clerk, "Call to Order", meeting_date=day(5))
    finalize(clerk, last["id"])
    empty = make_agenda(clerk, title="March", meeting_date=day(33))
    found = suggestion(clerk)
    assert found["draft"] == {"id": empty["id"], "title": "March", "item_count": 0} and found["meeting_date"] == day(33)
    sent = {"body": "City Council", "title": "March", "meeting_date": day(33), "agenda_id": empty["id"], "item_ids": [found["items"][0]["id"]]}
    assert ok(clerk.post("/api/agendas/next-meeting", json=sent), 201)["id"] == empty["id"]
    assert clerk.post("/api/agendas/next-meeting", json=sent).status_code == 409
    other = make_agenda(clerk, body="Parks Committee", meeting_date=day(33))
    assert clerk.post("/api/agendas/next-meeting", json={**sent, "agenda_id": other["id"]}).status_code == 400
    assert clerk.post("/api/agendas/next-meeting", json={**sent, "agenda_id": last["id"]}).status_code == 400
    foreign = clerk.post("/api/agendas/next-meeting", json={**sent, "agenda_id": other["id"], "body": "Parks Committee"})
    assert foreign.status_code == 404, "Items of another board are not copied"


def test_recorded_minutes_are_offered_until_they_are_sent_or_approved(clerk):
    held = make_agenda(clerk, "Call to Order", meeting_date=day(-10))
    finalize(clerk, held["id"])
    assert suggestion(clerk)["minutes"] is None
    patch_agenda(clerk, held["id"], minutes_attendance="Present: Lee")
    assert suggestion(clerk)["minutes"]["id"] == held["id"]
    then = make_agenda(clerk, meeting_date=day(20))
    ok(clerk.post(f"/api/agendas/{held['id']}/minutes/send-for-approval", json={"target_agenda_id": then["id"]}), 201)
    assert suggestion(clerk)["minutes"] is None


# ------------------------------------------------------------------ late items


def test_a_clerk_adds_a_late_item_with_its_file(clerk):
    agenda = make_agenda(clerk, "Paving")
    before = agenda["items"][0]["id"]
    assert clerk.post(f"/api/agendas/{agenda['id']}/late-items", json={"title": "Early"}).status_code == 409
    finalize(clerk, agenda["id"])
    asked = clerk.post(f"/api/agendas/{agenda['id']}/late-items", json={"title": "Emergency repair"})
    assert asked.status_code == 409 and len(get_agenda(clerk, agenda["id"])["items"]) == 1
    added = ok(add_late(clerk, agenda, section="New Business"), 201)
    item = next(i for i in added["items"] if i["id"] == added["new_item_id"])
    assert (item["title"], item["revision_status"], item["added_late"]) == ("Emergency repair", "addendum", True)
    assert added["amended_at"] and added["finalized_at"]
    assert added["activity_log"][0]["action"] == "late_item_added" and "The main broke today" in added["activity_log"][0]["note"]
    assert audits("agenda.late_item_added")
    ok(upload(clerk, agenda["id"], item["id"]), 201)
    refused = upload(clerk, agenda["id"], item["id"], "photo.png", PNG, "image/png")
    assert refused.status_code in (400, 422) and "Describe the picture" in refused.text
    assert upload(clerk, agenda["id"], before).status_code == 400, "The other items stay as they were published"


def test_a_late_pdf_meets_the_rule_for_public_files_at_once(clerk):
    agenda = make_agenda(clerk)
    finalize(clerk, agenda["id"])
    item = ok(add_late(clerk, agenda), 201)["new_item_id"]
    bad = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 9 9]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
    assert upload(clerk, agenda["id"], item, "plan.pdf", bad, "application/pdf").status_code in (400, 422)
    assert next(i for i in get_agenda(clerk, agenda["id"])["items"] if i["id"] == item)["documents"] == []


def test_nothing_is_added_once_the_meeting_is_over_or_cancelled(clerk):
    held = make_agenda(clerk, meeting_date=day(-1))
    finalize(clerk, held["id"])
    assert "over" in add_late(clerk, held).json()["detail"]
    coming = make_agenda(clerk)
    finalize(clerk, coming["id"])
    ok(agree(clerk, "POST", f"/api/agendas/{coming['id']}/cancel", reason="No quorum tonight"))
    assert "cancelled" in add_late(clerk, coming).json()["detail"]


# ------------------------------------------------------------------ cancelling


def test_a_cancelled_meeting_stays_public_and_takes_no_speakers(clerk, anon_client):
    agenda = make_agenda(clerk, "Paving", title="June")
    url = f"/api/agendas/{agenda['id']}"
    assert clerk.post(f"{url}/cancel").status_code == 409, "Nobody was told of it"
    finalize(clerk, agenda["id"])
    assert clerk.post(f"{url}/uncancel").status_code == 409
    assert ok(agree(clerk, "POST", f"{url}/cancel", reason="No quorum tonight"))["cancelled_at"]
    assert clerk.post(f"{url}/cancel").json()["detail"] == "This meeting is already cancelled."
    seen = ok(anon_client.get(f"/api/agendas/public/{agenda['id']}"))
    assert (seen["cancelled"], seen["comments_open"], seen["speakers_open"], seen["live_board_open"]) == (True, False, False, False)
    assert "No quorum" not in anon_client.get(f"/api/agendas/public/{agenda['id']}").text
    assert next(a for a in ok(anon_client.get("/api/agendas/public"))["items"] if a["id"] == agenda["id"])["cancelled_at"]
    signup = anon_client.post(f"/api/agendas/public/{agenda['id']}/speakers", json={"speaker_name": "Pat Lee", "email": "pat@example.com"})
    assert signup.status_code == 409 and "cancelled" in signup.json()["detail"]
    month = ok(anon_client.get("/api/calendar/public", params={"month": agenda["meeting_date"][:7]}))
    assert "Cancelled: June" in str(month)
    assert ok(agree(clerk, "POST", f"{url}/uncancel"))["cancelled_at"] is None
    assert ok(anon_client.get(f"/api/agendas/public/{agenda['id']}"))["speakers_open"] is True


def test_a_past_meeting_is_not_cancelled_and_reopening_forgets_it(clerk, admin_client):
    held = make_agenda(clerk, meeting_date=day(-1))
    finalize(clerk, held["id"])
    assert agree(clerk, "POST", f"/api/agendas/{held['id']}/cancel", reason="No quorum tonight").status_code == 409
    agenda = make_agenda(clerk)
    finalize(clerk, agenda["id"])
    ok(agree(clerk, "POST", f"/api/agendas/{agenda['id']}/cancel", reason="No quorum tonight"))
    assert patch_agenda(admin_client, agenda["id"], status="In-Progress Agendas")["cancelled_at"] is None


@pytest.mark.parametrize("path", ["readiness", "late-items", "cancel", "uncancel"])
def test_only_staff_who_manage_agendas_may(api_app, clerk, path):
    agenda = make_agenda(clerk)
    other = staff(api_app, "permits.manage")
    send = other.get if path == "readiness" else other.post
    assert send(f"/api/agendas/{agenda['id']}/{path}", **({} if path == "readiness" else {"json": {"title": "X"}})).status_code == 403
    assert other.get("/api/agendas/next-meeting", params={"body": "City Council"}).status_code == 403
