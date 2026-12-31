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
from tests.support.clock import set_clock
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


def test_the_deadline_itself_is_still_in_time(clerk, monkeypatch):
    agenda = make_agenda(clerk, "Paving", meeting_time="18:30")
    deadline = dt.datetime.fromisoformat(ready(clerk, agenda)["post_by"])
    set_clock(monkeypatch, deadline.isoformat())
    assert ready(clerk, agenda)["late"] is False
    set_clock(monkeypatch, (deadline + dt.timedelta(seconds=1)).isoformat())
    assert ready(clerk, agenda)["late"] is True


def test_an_uploaded_packet_needs_no_items(clerk):
    agenda = make_agenda(clerk)
    sql("UPDATE agendas SET uploaded_packet_key = 'x' WHERE id = %s", agenda["id"])
    assert ready(clerk, agenda)["notes"] == []


def test_the_list_says_when_to_post_until_the_day_of_the_meeting_is_over(clerk):
    today, yesterday = (make_agenda(clerk, meeting_date=day(offset))["id"] for offset in (0, -1))
    listed = {a["id"]: a["post_by"] for a in ok(clerk.get("/api/agendas"))}
    assert listed[today] and listed[yesterday] is None


# ------------------------------------------------------------------ the next meeting


@pytest.mark.parametrize(("was", "then"), [
    ("2027-01-12", "2027-02-09"), ("2026-12-08", "2027-01-12"), ("2027-03-31", "2027-04-28"), ("2027-06-29", "2027-07-27"),
    ("2027-01-07", "2027-02-04"), ("2027-01-14", "2027-02-11"),  # the last days of a first and a second week
])
def test_the_next_meeting_is_on_the_same_weekday_of_the_month(was, then):
    assert str(same_weekday_next_month(dt.date.fromisoformat(was))) == then


def test_a_board_without_a_published_meeting_starts_with_the_usual_time(clerk):
    make_agenda(clerk, "Paving", body="Parks Committee")
    usual = ok(clerk.get("/api/agendas/preferences"))["meeting_time"]
    assert suggestion(clerk, "Parks Committee") == {
        "title": "", "meeting_date": "", "meeting_time": usual, "items_from": "", "items": [], "minutes": None}


def test_the_next_agenda_starts_with_the_items_that_come_back(clerk):
    first = make_agenda(clerk, "Call to Order", "Sewer update", "Paving bid", title="Regular Meeting", meeting_date=day(-40))
    last = make_agenda(clerk, "Call to Order", "Sewer update", "Dog park", title=f"Regular Meeting {day(20)}", meeting_date=day(20), meeting_time="18:30")
    for agenda in (first, last):
        finalize(clerk, agenda["id"])
    found = suggestion(clerk)
    then = str(same_weekday_next_month(dt.date.fromisoformat(day(20))))
    assert (found["title"], found["meeting_date"], found["meeting_time"], found["items_from"]) == (f"Regular Meeting {then}", then, "18:30", last["title"])
    assert [(i["title"], i["standing"]) for i in found["items"]] == [("Call to Order", True), ("Sewer update", True), ("Dog park", False)]
    made = ok(clerk.post("/api/agendas/next-meeting", json={
        "body": "City Council", "title": found["title"], "meeting_date": then, "meeting_time": "18:30",
        "item_ids": [i["id"] for i in found["items"] if i["standing"]]}), 201)
    assert [(i["position"], i["title"], i["section"]) for i in made["items"]] == [(1, "Call to Order", "New Business"), (2, "Sewer update", "New Business")]
    assert made["finalized_at"] is None and made["id"] not in (first["id"], last["id"])


def test_an_agenda_in_progress_does_not_stand_in_the_way_of_another(clerk):
    last = make_agenda(clerk, "Call to Order", meeting_date=day(5))
    finalize(clerk, last["id"])
    following = suggestion(clerk)["meeting_date"]
    started = make_agenda(clerk, "Paving", meeting_date=following)
    found = suggestion(clerk)
    assert found["meeting_date"] == str(same_weekday_next_month(dt.date.fromisoformat(following))), "The day after the one that is taken"
    sent = {"body": "City Council", "title": "Extra", "meeting_date": following, "item_ids": [found["items"][0]["id"]]}
    assert ok(clerk.post("/api/agendas/next-meeting", json=sent), 201)["id"] != started["id"]
    assert len(get_agenda(clerk, started["id"])["items"]) == 1
    foreign = clerk.post("/api/agendas/next-meeting", json={**sent, "body": "Parks Committee"})
    assert foreign.status_code == 404, "Items of another board are not copied"


def test_a_meeting_can_be_suggested_for_today(clerk, monkeypatch):
    set_clock(monkeypatch, "2027-02-09T15:00:00+00:00")
    finalize(clerk, make_agenda(clerk, meeting_date="2027-01-12")["id"])
    assert suggestion(clerk)["meeting_date"] == "2027-02-09"


def test_only_a_dated_meeting_of_the_board_that_is_held_leads_to_the_next(clerk):
    last = make_agenda(clerk, "Call to Order", title="Regular Meeting", meeting_date=day(5))
    others = {
        "of another board": make_agenda(clerk, "Plat", title="Hearing", body="Parks Committee", meeting_date=day(8)),
        "cancelled": make_agenda(clerk, "Budget", title="Special Meeting", meeting_date=day(9)),
        "without a day": make_agenda(clerk, "Retreat", title="Workshop"),
    }
    for agenda in (last, *others.values()):
        finalize(clerk, agenda["id"])
    ok(agree(clerk, "POST", f"/api/agendas/{others['cancelled']['id']}/cancel", reason="No quorum tonight"))
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", others["without a day"]["id"])
    found = suggestion(clerk)
    then = str(same_weekday_next_month(dt.date.fromisoformat(day(5))))
    assert (found["title"], found["meeting_date"], [i["title"] for i in found["items"]]) == ("Regular Meeting", then, ["Call to Order"])
    make_agenda(clerk, body="Parks Committee", meeting_date=then)
    assert suggestion(clerk)["meeting_date"] == then, "Another board may meet on the same day"


def held_with_minutes(client, offset):
    agenda = make_agenda(client, "Call to Order", meeting_date=day(offset))
    finalize(client, agenda["id"])
    patch_agenda(client, agenda["id"], minutes_attendance="Present: Lee")
    return agenda


def test_the_minutes_of_a_meeting_held_today_are_offered(clerk):
    held = held_with_minutes(clerk, 0)
    assert suggestion(clerk)["minutes"]["id"] == held["id"]


def test_what_was_done_about_other_minutes_does_not_count(clerk):
    earlier, held = held_with_minutes(clerk, -40), held_with_minutes(clerk, -10)
    coming = make_agenda(clerk, meeting_date=day(20))
    ok(clerk.post(f"/api/agendas/{earlier['id']}/minutes/send-for-approval", json={"target_agenda_id": coming["id"]}), 201)
    assert suggestion(clerk)["minutes"]["id"] == held["id"]
    ok(clerk.post(f"/api/agendas/{held['id']}/minutes/send-for-approval", json={"target_agenda_id": coming["id"]}), 201)
    assert suggestion(clerk)["minutes"] is None
    sql("UPDATE agenda_items SET agenda_id = NULL WHERE source_agenda_id = %s", held["id"])
    assert suggestion(clerk)["minutes"]["id"] == held["id"], "It was taken off the agenda again"


def test_a_motion_recorded_at_another_meeting_gives_this_one_no_minutes(clerk):
    earlier, held = (make_agenda(clerk, "Paving", meeting_date=day(offset)) for offset in (-40, -10))
    for agenda in (earlier, held):
        finalize(clerk, agenda["id"])
    sql("UPDATE agenda_items SET minutes_action = 'Approved' WHERE id = %s", earlier["items"][0]["id"])
    assert suggestion(clerk)["minutes"] is None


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
    early = clerk.post(f"/api/agendas/{agenda['id']}/late-items", json={"title": "Early"})
    assert early.status_code == 409 and "not published yet" in early.json()["detail"]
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


def test_a_clerk_takes_back_a_file_of_a_late_item(clerk):
    agenda = make_agenda(clerk, "Paving")
    before = agenda["items"][0]["id"]
    early = ok(upload(clerk, agenda["id"], before), 201)["items"][0]["documents"][0]["id"]
    finalize(clerk, agenda["id"])
    item = ok(add_late(clerk, agenda), 201)["new_item_id"]
    added = ok(upload(clerk, agenda["id"], item, title="Wrong memo"), 201)
    assert audits("agenda.late_file_added")
    late = next(i for i in added["items"] if i["id"] == item)["documents"][0]["id"]
    url = f"/api/agendas/{agenda['id']}/items/{item}/documents/{late}"
    asked = clerk.delete(url)
    assert asked.status_code == 409 and "Residents can read it now" in asked.text
    sql("DELETE FROM agenda_packet_queue")
    left = ok(agree(clerk, "DELETE", url))
    assert next(i for i in left["items"] if i["id"] == item)["documents"] == []
    assert left["activity_log"][0]["action"] == "late_file_removed" and "Wrong memo" in left["activity_log"][0]["note"]
    assert audits("agenda.document_deleted") and sql("SELECT count(*) FROM agenda_packet_queue") == (1,)
    refused = clerk.delete(f"/api/agendas/{agenda['id']}/items/{before}/documents/{early}")
    assert refused.status_code == 400 and "cannot be changed" in refused.json()["detail"]


def test_a_late_item_is_an_ordinary_one_once_the_agenda_is_published_again(clerk, admin_client):
    agenda = make_agenda(clerk)
    finalize(clerk, agenda["id"])
    item = ok(add_late(clerk, agenda), 201)["new_item_id"]
    other = make_agenda(clerk)
    finalize(clerk, other["id"])
    elsewhere = ok(add_late(clerk, other), 201)["new_item_id"]
    patch_agenda(admin_client, agenda["id"], status="In-Progress Agendas")
    again = finalize(clerk, agenda["id"])
    ok(upload(clerk, other["id"], elsewhere), 201)
    assert [i["added_late"] for i in again["items"]] == [False]
    assert upload(clerk, agenda["id"], item).status_code == 400


def test_a_file_still_on_its_way_when_the_agenda_is_published_again_is_refused(clerk, monkeypatch):
    """A late item takes files also once its agenda is published, but this one has only had the checks of a draft."""
    from app.modules.agendas import item_documents

    agenda = make_agenda(clerk)
    finalize(clerk, agenda["id"])
    item = ok(add_late(clerk, agenda), 201)["new_item_id"]
    [status, published] = sql("SELECT status, finalized_at FROM agendas WHERE id = %s", agenda["id"])
    sql("UPDATE agendas SET status = 'In-Progress Agendas', finalized_at = NULL WHERE id = %s", agenda["id"])
    store = item_documents.staged_object

    def published_meanwhile(*args, **kwargs):
        sql("UPDATE agendas SET status = %s, finalized_at = %s WHERE id = %s", status, published, agenda["id"])
        return store(*args, **kwargs)

    monkeypatch.setattr(item_documents, "staged_object", published_meanwhile)
    refused = upload(clerk, agenda["id"], item)
    assert refused.status_code == 409 and "just published" in refused.json()["detail"]
    assert next(i for i in get_agenda(clerk, agenda["id"])["items"] if i["id"] == item)["documents"] == []


@pytest.mark.parametrize("path", ["cancel", "late-items"])
def test_an_agenda_that_was_deleted_is_said_to_be_gone(clerk, path):
    gone = clerk.post(f"/api/agendas/999999/{path}", json={"title": "Emergency repair"})
    assert (gone.status_code, gone.json()["detail"]) == (404, "Agenda not found")


def test_a_late_item_takes_files_only_through_its_own_agenda(clerk):
    agenda, other = make_agenda(clerk), make_agenda(clerk)
    for published in (agenda, other):
        finalize(clerk, published["id"])
    item = ok(add_late(clerk, agenda), 201)["new_item_id"]
    refused = upload(clerk, other["id"], item)
    assert refused.status_code == 400 and "cannot be changed" in refused.json()["detail"]


def test_the_day_of_the_meeting_is_not_too_late(clerk):
    today = make_agenda(clerk, meeting_date=day(0))
    finalize(clerk, today["id"])
    ok(add_late(clerk, today), 201)
    ok(agree(clerk, "POST", f"/api/agendas/{today['id']}/cancel", reason="No quorum tonight"))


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
    untold = clerk.post(f"{url}/cancel")
    assert untold.status_code == 409 and "not been told" in untold.json()["detail"]
    finalize(clerk, agenda["id"])
    assert clerk.post(f"{url}/uncancel").json()["detail"] == "This meeting is not cancelled."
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


def test_the_live_board_opens_on_the_day_unless_the_meeting_is_cancelled(clerk, anon_client):
    today, coming = make_agenda(clerk, meeting_date=day(0)), make_agenda(clerk, meeting_date=day(5))
    for agenda in (today, coming):
        finalize(clerk, agenda["id"])

    def board_open(agenda):
        return ok(anon_client.get(f"/api/agendas/public/{agenda['id']}"))["live_board_open"]

    assert (board_open(today), board_open(coming)) == (True, False)
    ok(agree(clerk, "POST", f"/api/agendas/{today['id']}/cancel", reason="No quorum tonight"))
    assert board_open(today) is False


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
