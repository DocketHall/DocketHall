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

"""What the staff of a meeting cannot take back asks first."""

from datetime import datetime, timedelta

import pytest

from tests.support.agendas import HELD, finalize, make_agenda, patch_agenda
from tests.support.platform import blank_pdf
from tests.support.mail import collect, to
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree, question
from tests.support.website import subscribe

FINAL = "This cannot be undone."
CAPTIONS = b"WEBVTT\n\n00:00.000 --> 00:02.000\nGood evening\n"


@pytest.fixture()
def item(admin_client):
    """The address of an item with one document."""
    agenda = make_agenda(admin_client, "Paving")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    ok(admin_client.post(f"{url}/text-documents", json={"title": "Memo", "content": "Pave it."}), 201)
    return url


def test_removing_an_item_or_its_document(admin_client, item):
    document = sql("SELECT max(id) FROM agenda_documents")[0]
    asked = question(admin_client.delete(item))
    assert (asked["title"], asked["because"]) == ("Delete the item “Paving”?", ["Its documents go too.", FINAL])
    assert question(admin_client.delete(f"{item}/documents/{document}"))["title"] == "Delete the document “Memo”?"
    ok(agree(admin_client, "DELETE", f"{item}/documents/{document}"))
    assert question(admin_client.delete(item))["because"] == [FINAL]


def test_moving_an_item_to_the_backlog_does_not_ask_but_deleting_it_there_does(admin_client, item):
    ok(admin_client.post(f"{item}/move-to-backlog"))
    number = sql("SELECT max(id) FROM agenda_items WHERE agenda_id IS NULL")[0]
    url, document = f"/api/agendas/backlog/{number}", sql("SELECT max(id) FROM agenda_documents")[0]
    asked = question(admin_client.delete(url))
    assert (asked["title"], asked["because"]) == ("Delete “Paving” from the backlog?", ["Deleted with it: 1 document.", FINAL])
    assert question(admin_client.delete(f"{url}/documents/{document}"))["title"] == "Delete the document “Memo”?"
    ok(agree(admin_client, "DELETE", f"{url}/documents/{document}"))
    assert question(admin_client.delete(url))["because"] == [FINAL]


def test_changing_the_text_of_a_shared_template(admin_client):
    made = ok(admin_client.post("/api/agendas/doc-templates", json={
        "name": f"Zoning {uid()}", "doc_kind": "ordinance", "description": "", "body_template": "Old text",
    }), 201)
    url = f"/api/agendas/doc-templates/{made['id']}"
    ok(admin_client.patch(url, json={"description": "For zoning", "body_template": " Old text "}))  # the text stays
    assert question(admin_client.patch(url, json={"body_template": "New text"}))["title"] == f"Replace the text of the template “{made['name']}”?"
    assert ok(agree(admin_client, "PATCH", url, json={"body_template": "New text"}))["body_template"] == "New text"
    assert question(admin_client.delete(url))["because"] == ["Documents made from it stay as they are.", FINAL]


def test_approving_minutes_asks_once(admin_client):
    agenda = make_agenda(admin_client, title="Regular Meeting", meeting_date=HELD)["id"]
    url = f"/api/agendas/{agenda}"
    asked = question(admin_client.patch(url, json={"minutes_status": "approved"}))
    assert asked["title"] == "Approve the minutes of “Regular Meeting”?"
    assert "only an administrator" in asked["because"][0]
    ok(admin_client.patch(url, json={"minutes_status": "draft"}))
    patch_agenda(admin_client, agenda, minutes_status="approved")
    ok(admin_client.patch(url, json={"minutes_status": "approved", "minutes_attendance": "Present: Lee"}))


def test_replacing_and_removing_captions(admin_client):
    agenda = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda, media_url="https://example.com/meeting.mp4", media_type="video")
    url = f"/api/agendas/{agenda}/captions"
    ok(admin_client.delete(url))  # there are none
    ok(admin_client.post(url, files={"file": ("old.vtt", CAPTIONS, "text/vtt")}))
    new = {"files": {"file": ("new.vtt", CAPTIONS, "text/vtt")}}
    assert question(admin_client.post(url, **new))["title"] == "Replace old.vtt with new.vtt?"
    ok(agree(admin_client, "POST", url, **new))
    moved = {"media_url": "https://example.com/other.mp4", "media_type": "video"}
    for res in (admin_client.delete(url), admin_client.patch(f"/api/agendas/{agenda}", json=moved)):
        assert question(res)["title"] == "Delete the caption file new.vtt?"
    patch_agenda(admin_client, agenda, **moved)
    ok(admin_client.patch(f"/api/agendas/{agenda}", json={**moved, "media_url": "https://example.com/third.mp4"}))


def test_a_question_about_a_file_names_the_one_this_meeting_has(admin_client, monkeypatch):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_pdf_upload_policy", lambda *_, **__: None)
    meetings = [f"/api/agendas/{make_agenda(admin_client)['id']}" for _ in range(2)]
    for n, url in enumerate(meetings):  # the first file of each replaces nothing
        patch_agenda(admin_client, url.rpartition("/")[2], media_url="https://example.com/meeting.mp4", media_type="video")
        ok(admin_client.post(f"{url}/captions", files={"file": (f"{n}.vtt", CAPTIONS, "text/vtt")}))
        ok(admin_client.post(f"{url}/packet-pdf", files={"file": (f"p{n}.pdf", blank_pdf(), "application/pdf")}))
    for n, url in enumerate(meetings):
        assert question(admin_client.delete(f"{url}/captions"))["title"] == f"Delete the caption file {n}.vtt?"
        again = admin_client.post(f"{url}/packet-pdf", files={"file": ("new.pdf", blank_pdf(), "application/pdf")})
        assert question(again)["title"] == f"Replace p{n}.pdf with new.pdf?"
        assert question(admin_client.delete(f"{url}/packet-pdf"))["title"] == f"Delete the uploaded PDF p{n}.pdf?"


def test_deleting_a_draft_says_what_becomes_of_its_items(admin_client):
    agenda = make_agenda(admin_client, "Paving", "Parks")["id"]
    assert question(admin_client.delete(f"/api/agendas/{agenda}"))["because"] == [
        "2 items that are on no other agenda will move to Todos & Backlog.", FINAL]


def test_deleting_a_proposal_counts_only_its_own_files(admin_client):
    url = "/api/agendas/council/submissions"
    first, second = (ok(admin_client.post(url, json={"title": title}), 201)["id"] for title in ("Crosswalk", "Bench"))
    ok(admin_client.post(f"{url}/{second}/documents", files={"file": ("map.txt", b"Map", "text/plain")}), 201)
    for number, title, said in ((first, "Crosswalk", [FINAL]), (second, "Bench", ["Deleted with it: 1 file.", FINAL])):
        asked = question(admin_client.delete(f"{url}/{number}"))
        assert (asked["title"], asked["because"]) == (f"Delete the proposal “{title}”?", said)
    ok(agree(admin_client, "DELETE", f"{url}/{first}"))
    assert sql("SELECT array_agg(id) FROM council_submissions") == ([second],)


def test_taking_a_speaker_off_the_list(admin_client):
    agenda = make_agenda(admin_client)["id"]
    ok(admin_client.post(f"/api/agendas/{agenda}/speakers", json={"speaker_name": "Lee"}), 201)
    url = f"/api/agendas/{agenda}/speakers/{sql('SELECT max(id) FROM agenda_speakers')[0]}"
    assert question(admin_client.delete(url))["title"] == "Delete the speaker Lee?"
    ok(agree(admin_client, "DELETE", url))


def _in(days):
    """A day that many days from today in the city."""
    from app.values.civic_time import city_today
    from app.db import pool

    with pool.connection() as conn:
        return (city_today(conn) + timedelta(days=days)).isoformat()


@pytest.mark.parametrize(("days", "late", "reason"), [(0, True, True), (1, True, True), (30, False, False), (-3, False, False)])
def test_less_notice_than_promised_needs_a_reason_while_the_meeting_is_to_come(admin_client, days, late, reason):
    agenda = make_agenda(admin_client, meeting_date=_in(days), meeting_time="18:00")["id"]
    asked = question(admin_client.patch(f"/api/agendas/{agenda}", json={"status": "Finalized Agendas"}))
    assert any("less notice than the 72 hours the city gives" in line for line in asked["because"]) is late
    assert any(line.startswith("The meeting was on ") for line in asked["because"]) is (days < 0)
    assert bool(asked["reason"]) is reason
    finalize(admin_client, agenda)


@pytest.mark.parametrize(("promised", "before", "said"), [
    (72, 72, ""), (72, 71.5, "72 hours"), (72, 0, "72 hours"), (72, -1, "72 hours"), (1, 0.5, "1 hour"), (0, -1, ""),
])
def test_notice_is_counted_to_the_start_of_the_meeting(admin_client, promised, before, said):
    from app.values.civic_time import city_timezone
    from app.db import pool
    from app.modules.agendas.publishing import _short_notice

    ok(admin_client.put("/api/agendas/preferences", json={"posting_notice_hours": promised}))
    with pool.connection() as conn:
        starts = datetime(2027, 3, 1, 18, tzinfo=city_timezone(conn))
        found = _short_notice(conn, {"meeting_date": starts.date(), "meeting_time": "18:00"}, starts - timedelta(hours=before))
    # Nothing in it changes while the clerk writes the reason.
    assert found == (said and f"The meeting is on 1 Mar 2027, 6:00 PM. That is less notice than the {said} the city gives before a meeting.")


def test_the_reason_for_short_notice_counts_although_time_passed_since_the_question(admin_client, monkeypatch):
    from app.modules.agendas import publishing

    asked = [publishing._short_notice]
    texts = []
    monkeypatch.setattr(publishing, "_short_notice", lambda conn, agenda, posted: texts.append(
        asked[0](conn, agenda, posted + timedelta(hours=len(texts)))) or texts[-1])
    agenda = make_agenda(admin_client, meeting_date=_in(1), meeting_time="23:59")["id"]
    ok(agree(admin_client, "PATCH", f"/api/agendas/{agenda}", json={"status": "Finalized Agendas"}, reason="The hall was closed"))
    assert len(texts) == 2 and len(set(texts)) == 1


@pytest.mark.parametrize(("days", "told"), [(30, 1), (-3, 0)])
def test_deleting_a_published_agenda_tells_its_readers_unless_the_meeting_is_over(admin_client, monkeypatch, days, told):
    sent, reader = collect(monkeypatch), subscribe("agendas")
    agenda = make_agenda(admin_client, meeting_date=_in(days))["id"]
    finalize(admin_client, agenda)
    sent.clear()
    asked = question(admin_client.delete(f"/api/agendas/{agenda}"))
    assert any(line.startswith("This emails 1 person") for line in asked["because"]) is bool(told)
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda}"))
    assert ["Withdrawn" in mail["subject"] for mail in to(sent, reader)] == [True] * told
