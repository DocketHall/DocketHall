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
"""Publishing many imported meetings at once."""

import pytest

from tests.support.agendas import get_agenda, make_agenda
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql
from tests.support.platform import blank_pdf
from tests.support.questions import agree, question

ROUTE = "/api/agendas/past-meetings"
_made = iter(range(1, 10_000))


@pytest.fixture(autouse=True)
def _no_past_meetings(api_client):
    sql("DELETE FROM agendas WHERE meeting_date < '2015-01-01'")
    yield
    sql("DELETE FROM agendas WHERE meeting_date < '2015-01-01'")


@pytest.fixture()
def clerk(api_client, monkeypatch):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_pdf_upload_policy", lambda *_, **__: None)  # tested on its own
    return staff("agendas.manage")


@pytest.fixture()
def strict():
    before = sql("SELECT publish_policy FROM pdf_accessibility_settings")[0]
    sql("UPDATE pdf_accessibility_settings SET publish_policy = 'strict'")
    yield
    sql("UPDATE pdf_accessibility_settings SET publish_policy = %s", before)


def bring(client, day="2012-05-08", kind="packet", name="a.pdf"):
    """Import one file, of which nothing waits to be read. Returns the agenda's id."""
    values = {"meeting_date": day, "body": "City Council", "file_kind": kind}
    files = {"file": (name, blank_pdf() + f"\n% publish {next(_made)}".encode(), "application/pdf")}
    agenda = ok(client.post(f"{ROUTE}/files", data=values, files=files))["agenda_id"]
    sql("DELETE FROM agenda_scan_queue WHERE agenda_id = %s", agenda)
    return agenda


def waiting(client):
    return ok(client.get(f"{ROUTE}/waiting"))


def publish(client, *ids, **more):
    return agree(client, "POST", f"{ROUTE}/publish", json={"agenda_ids": list(ids), **more})


def test_only_staff_who_manage_agendas_publish(api_client, anon_client):
    for client, status in ((anon_client, 401), (staff("agendas.view"), 403)):
        assert client.get(f"{ROUTE}/waiting").status_code == status
        assert client.post(f"{ROUTE}/publish", json={"agenda_ids": [1]}).status_code == status


def test_only_imported_drafts_of_past_meetings_wait(admin_client, clerk):
    make_agenda(admin_client, meeting_date="2012-04-10")  # typed, not imported
    later, first, scheduled, cancelled = bring(clerk, "2012-06-12"), bring(clerk, name="packet.pdf"), bring(clerk, "2012-07-10"), bring(clerk, "2012-08-14")
    bring(clerk, kind="minutes", name="minutes.pdf")
    bring(clerk, kind="attachment", name="map.pdf")
    sql("UPDATE agendas SET scheduled_publish_at = now() + interval '1 day' WHERE id = %s", scheduled)
    sql("UPDATE agendas SET cancelled_at = now() WHERE id = %s", cancelled)
    sql("INSERT INTO agenda_scan_queue (agenda_id, kind, object_key) VALUES (%s, 'packet', 'x')", later)
    found = waiting(clerk)
    assert [(m["id"], m["still_reading"]) for m in found] == [(first, False), (later, True)]
    assert found[0] == {"id": first, "title": "Regular Meeting", "body": "City Council", "meeting_date": "2012-05-08", "packet": "packet.pdf",
                        "minutes": "minutes.pdf", "attachments": 1, "minutes_approved": False, "may_be_closed": False, "may_list_people": False, "still_reading": False}


def test_an_attachment_alone_is_enough_to_wait(clerk):
    assert [m["id"] for m in waiting(clerk)] == [] and [bring(clerk, kind="attachment")] == [m["id"] for m in waiting(clerk)]


def test_many_become_public_at_once_and_nobody_is_emailed(clerk, api_client):
    ids = [bring(clerk), bring(clerk, "2012-06-12")]
    mail = sql("SELECT count(*) FROM core_outbox")
    asked = question(clerk.post(f"{ROUTE}/publish", json={"agenda_ids": ids}))
    assert asked["title"] == "Publish 2 past meetings?" and "Anyone can then read them on the city's website. Nobody is emailed." in asked["because"]
    assert api_client.get(f"/api/agendas/public/{ids[0]}").status_code in (403, 404)
    assert ok(publish(clerk, *ids)) == {"published": 2, "refused": []}
    for agenda in ids:
        ok(api_client.get(f"/api/agendas/public/{agenda}"))
        assert sql("SELECT count(*) FROM first_publications WHERE topic = 'agendas' AND item_id = %s", agenda) == (1,)
    assert sql("SELECT count(*) FROM core_outbox") == mail
    assert waiting(clerk) == [] and publish(clerk, *ids).status_code == 404


def test_minutes_are_public_only_when_staff_approve_them(clerk, api_client):
    hidden, shown, without = bring(clerk, kind="minutes"), bring(clerk, "2012-06-12", "minutes"), bring(clerk, "2012-07-10")
    asked = question(clerk.post(f"{ROUTE}/publish", json={"agenda_ids": [hidden]}))
    assert "The minutes of 1 meeting stay hidden until they are approved." in asked["because"]
    ok(publish(clerk, hidden))
    asked = question(clerk.post(f"{ROUTE}/publish", json={"agenda_ids": [shown, without], "approve_minutes": True}))
    assert "The minutes of 1 meeting are approved too. After that only an administrator can change them." in asked["because"]
    ok(publish(clerk, shown, without, approve_minutes=True))
    assert [get_agenda(clerk, a)["minutes_status"] for a in (hidden, shown, without)] == ["draft", "approved", "draft"]
    assert api_client.get(f"/api/agendas/public/{hidden}/minutes.pdf").status_code in (403, 404)
    assert api_client.get(f"/api/agendas/public/{shown}/minutes.pdf").status_code == 200
    assert [a[3] for a in audits("agenda.minutes_approved") if a[3] in {str(hidden), str(shown), str(without)}] == [str(shown)]


@pytest.mark.parametrize("where", ["name", "attachment", "minutes", "packet"])
def test_a_meeting_that_looks_closed_is_pointed_out_first(clerk, where):
    kind = "attachment" if where == "attachment" else "packet"
    agenda = bring(clerk, kind=kind, name="Closed session.pdf" if where in ("name", "attachment") else "a.pdf")
    if where in ("minutes", "packet"):
        sql(f"UPDATE agendas SET uploaded_{where}_text = 'Closed session of the council' WHERE id = %s", agenda)
    plain = bring(clerk, "2012-06-12")
    assert [m["may_be_closed"] for m in waiting(clerk)] == [True, False]
    asked = question(clerk.post(f"{ROUTE}/publish", json={"agenda_ids": [agenda, plain]}))
    assert asked["danger"] and asked["because"][0] == "These look like closed meetings. Check that the public may see them: City Council, 8 May 2012."


@pytest.mark.parametrize("where", ["minutes", "packet", "attachment"])
def test_a_meeting_with_many_phone_numbers_is_pointed_out_first(clerk, where):
    agenda, plain = bring(clerk, kind="attachment" if where == "attachment" else "packet"), bring(clerk, "2012-06-12")
    people = "\n".join(f"A. Resident (651) 555-01{n:02}" for n in range(10))
    few = "\n".join(["City hall 651-555-0100"] * 20 + [f"Office 651.555.02{n:02}" for n in range(8)])
    sql("UPDATE agendas SET uploaded_packet_text = %s WHERE id = %s", few, plain)
    if where == "attachment":
        sql("INSERT INTO agenda_document_texts (document_id, object_key, text) SELECT d.id, d.object_key, %s FROM agenda_documents d "
            "JOIN agenda_items i ON i.id = d.agenda_item_id WHERE i.agenda_id = %s", people, agenda)
    else:
        sql(f"UPDATE agendas SET uploaded_{where}_text = %s WHERE id = %s", people, agenda)
    assert [m["may_list_people"] for m in waiting(clerk)] == [True, False]
    asked = question(clerk.post(f"{ROUTE}/publish", json={"agenda_ids": [agenda, plain]}))
    assert asked["danger"] and asked["because"][0] == "These have many phone numbers, so they may list residents: City Council, 8 May 2012."


def test_a_scan_still_being_read_is_pointed_out(clerk):
    agenda = bring(clerk)
    sql("INSERT INTO agenda_scan_queue (agenda_id, kind, object_key) VALUES (%s, 'packet', 'x')", agenda)
    asked = question(clerk.post(f"{ROUTE}/publish", json={"agenda_ids": [agenda]}))
    assert "The scans of 1 meeting are still being read, so a closed meeting among them may not be noticed." in asked["because"]


def test_one_that_cannot_be_published_does_not_hold_back_the_others(clerk, admin_client, strict):
    bad, good = bring(clerk, kind="attachment"), bring(clerk, "2012-06-12")
    done = ok(publish(clerk, bad, good, reason="An old file, kept as it was"))
    assert done["published"] == 1 and [r["id"] for r in done["refused"]] == [bad]
    assert "accessibility checks" in done["refused"][0]["problem"]
    without_reason = ok(publish(admin_client, bad))
    assert without_reason["published"] == 0 and "Give a reason" in without_reason["refused"][0]["problem"]
    assert ok(publish(admin_client, bad, reason="An old file, kept as it was")) == {"published": 1, "refused": []}
    assert "An old file, kept as it was" in sql(
        "SELECT summary FROM core_audit_log WHERE action = 'pdf.accessibility_override' ORDER BY id DESC LIMIT 1")[0]


def test_nothing_is_published_in_a_demo(clerk, monkeypatch):
    agenda = bring(clerk)
    monkeypatch.setattr("app.auth.config.is_demo_mode", lambda: True)
    assert clerk.post(f"{ROUTE}/publish", json={"agenda_ids": [agenda]}).status_code == 403
