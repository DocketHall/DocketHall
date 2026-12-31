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

"""What is done to one agenda, backlog item or proposal leaves the others alone, also when two people work at once."""

from datetime import date

import io

import pytest
from pypdf import PdfWriter

from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.complaints import staff
from tests.support.payments import ok, sql
from tests.support.questions import agree

BACKLOG = "/api/agendas/backlog"
PROPOSALS = "/api/agendas/council/submissions"


def call(function, *args):
    from app.db import pool

    with pool.connection() as conn:
        return function(conn, *args)


def make_todo(admin, title, **fields) -> int:
    ok(admin.post(BACKLOG, json={"title": title, **fields}), 201)
    return sql("SELECT max(id) FROM agenda_items")[0]


def item(number):
    return sql("SELECT recurrence, recurrence_month, target_date, completed_at FROM agenda_items WHERE id = %s", number)


def items_of(agenda) -> list[int]:
    return [i["id"] for i in agenda["items"]]


def add_note(admin, agenda, number, title="Note"):
    url = f"/api/agendas/{agenda['id']}/items/{number}/text-documents"
    return admin.post(url, json={"title": title, "content": "Text"})


def position_of(title) -> int:
    return sql("SELECT position FROM agenda_documents WHERE title = %s", title)[0]


# ------------------------------------------------------------------ todos and backlog


def test_a_change_to_one_todo_keeps_its_own_schedule(admin_client):
    make_todo(admin_client, "Budget", target_date="2027-01-01", recurrence="yearly")
    plain = make_todo(admin_client, "Sidewalk")
    ok(admin_client.patch(f"{BACKLOG}/{plain}", json={"title": "Sidewalks"}))
    assert item(plain)[:3] == ("none", None, None)
    assert admin_client.patch(f"{BACKLOG}/999999", json={"title": "Gone"}).status_code == 404


@pytest.mark.parametrize("month", [1, 12])
def test_a_first_agenda_todo_needs_a_month_and_keeps_it(admin_client, month):
    todo = make_todo(admin_client, "Elections")
    url = f"{BACKLOG}/{todo}"
    for wrong in ({}, {"recurrence_month": 13}):
        assert admin_client.patch(url, json={"recurrence": "first_agenda_month", **wrong}).status_code == 400
    ok(admin_client.patch(url, json={"recurrence": "first_agenda_month", "recurrence_month": month}))
    ok(admin_client.patch(url, json={"title": "Officers"}))
    assert item(todo)[:2] == ("first_agenda_month", month)


def test_a_todo_is_completed_once_when_it_is_first_marked_done(admin_client):
    todo = make_todo(admin_client, "Sidewalk")
    url = f"{BACKLOG}/{todo}"
    ok(admin_client.patch(url, json={"title": "Sidewalks"}))
    assert item(todo)[3] is None
    ok(admin_client.patch(url, json={"todo_status": "done"}))
    completed = item(todo)[3]
    ok(admin_client.patch(url, json={"todo_status": "done"}))
    ok(admin_client.patch(url, json={"title": "Paths"}))
    assert completed is not None and item(todo)[3] == completed


def test_the_backlog_does_not_open_an_agendas_files(admin_client):
    agenda = make_agenda(admin_client, "Item")
    ok(add_note(admin_client, agenda, items_of(agenda)[0]), 201)
    number = sql("SELECT id FROM agenda_documents")[0]
    assert admin_client.get(f"{BACKLOG}/documents/{number}/download").status_code == 404


def test_a_file_is_not_added_to_a_todo_that_has_just_left_the_backlog(admin_client, monkeypatch):
    from app.modules.agendas import backlog

    agenda, todo = make_agenda(admin_client), make_todo(admin_client, "Sidewalk")
    name_key = backlog.tenant_object_key

    def move_first(key):
        sql("UPDATE agenda_items SET agenda_id = %s WHERE id = %s", agenda["id"], todo)
        return name_key(key)

    monkeypatch.setattr(backlog, "tenant_object_key", move_first)
    res = admin_client.post(f"{BACKLOG}/{todo}/documents", files={"file": ("a.txt", b"text", "text/plain")})
    assert res.status_code == 404
    assert sql("SELECT count(*) FROM agenda_documents")[0] == 0


# ------------------------------------------------------------------ files on agenda items


def test_each_item_numbers_its_own_files(admin_client):
    agenda = make_agenda(admin_client, "First", "Second", "Third")
    first, second, third = items_of(agenda)
    for title in ("one", "two"):
        ok(add_note(admin_client, agenda, first, title), 201)
    ok(add_note(admin_client, agenda, second, "other"), 201)
    url = f"/api/agendas/{agenda['id']}/items/{third}/generate-document"
    ok(admin_client.post(url, json={"title": "Resolution", "body": "Resolved."}), 201)
    assert (position_of("other"), position_of("Resolution")) == (1, 1)


def test_a_document_is_not_written_for_an_item_that_has_just_left_the_agenda(admin_client, monkeypatch):
    from app.modules.agendas import item_documents

    agenda, later = make_agenda(admin_client, "Item"), make_agenda(admin_client)
    number = items_of(agenda)[0]
    render = item_documents.render_legislative_document_pdf

    def move_first(**kwargs):
        sql("UPDATE agenda_items SET agenda_id = %s WHERE id = %s", later["id"], number)
        return render(**kwargs)

    monkeypatch.setattr(item_documents, "render_legislative_document_pdf", move_first)
    url = f"/api/agendas/{agenda['id']}/items/{number}/generate-document"
    assert admin_client.post(url, json={"title": "Resolution", "body": "Resolved."}).status_code == 404
    assert sql("SELECT count(*) FROM agenda_documents")[0] == 0


def test_an_unknown_agenda_document_is_not_found(admin_client):
    agenda = make_agenda(admin_client, "Item")
    assert admin_client.get(f"/api/agendas/{agenda['id']}/documents/999999/pdf").status_code == 404


def test_a_packet_is_not_saved_on_a_meeting_that_has_just_been_deleted(admin_client, monkeypatch):
    from app.modules.agendas import uploaded_pdfs

    agenda = make_agenda(admin_client)["id"]

    def delete_first(raw):
        sql("DELETE FROM agendas WHERE id = %s", agenda)
        return ""

    monkeypatch.setattr(uploaded_pdfs, "extract_pdf_text", delete_first)
    pdf, writer = io.BytesIO(), PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(pdf)
    res = agree(admin_client, "POST", f"/api/agendas/{agenda}/packet-pdf", files={"file": ("a.pdf", pdf.getvalue(), "application/pdf")},
                            reason="A test run")
    assert res.status_code == 404


# ------------------------------------------------------------------ what the public sees and sends


def test_a_draft_agenda_is_not_shown_to_the_public(admin_client, anon_client):
    agenda = make_agenda(admin_client, "Item", meeting_date=COMING)["id"]
    assert anon_client.get(f"/api/agendas/public/{agenda}").status_code == 404


def published(admin) -> int:
    agenda = make_agenda(admin, meeting_date=COMING)["id"]
    finalize(admin, agenda)
    return agenda


def comment(client, agenda, body="abc"):
    return client.post(f"/api/agendas/public/{agenda}/comments", json={"body": body})


def add_comments(agenda, count):
    sql("INSERT INTO agenda_public_comments (agenda_id, author_name, body) "
        "SELECT %s, 'Pat', 'Hello' FROM generate_series(1, %s)", agenda, count)


def test_one_account_sends_ten_comments_of_three_letters_or_more(admin_client, applicant_client):
    agenda = published(admin_client)
    assert comment(applicant_client, agenda, "ab").status_code == 400
    for _ in range(10):
        ok(comment(applicant_client, agenda), 201)
    assert comment(applicant_client, agenda).status_code == 429


def test_an_agenda_takes_two_hundred_comments(admin_client, applicant_client):
    agenda = published(admin_client)
    add_comments(agenda, 199)
    ok(comment(applicant_client, agenda), 201)
    assert comment(admin_client, agenda).status_code == 429


def test_one_connection_has_its_own_share_of_comments(admin_client, applicant_client, monkeypatch):
    monkeypatch.setattr("app.modules.agendas.comments._MAX_PUBLIC_COMMENTS_PER_CLIENT_PER_AGENDA", 1)
    agenda = published(admin_client)
    ok(comment(applicant_client, agenda), 201)
    assert comment(admin_client, agenda).status_code == 429


# ------------------------------------------------------------------ rows asked for one at a time


def test_an_item_is_looked_up_on_its_own_agenda(admin_client):
    from app.modules.agendas import queries

    first, second = make_agenda(admin_client, "A", "B"), make_agenda(admin_client, "C")
    (_, b), (c,) = items_of(first), items_of(second)
    assert call(queries.agenda_item, first["id"], b)["title"] == "B"
    assert call(queries.agenda_item, first["id"], c) is None
    assert call(queries.newest_item, first["id"])["id"] == b


def test_moving_one_items_files_leaves_the_others(admin_client):
    from app.modules.agendas import queries

    agenda = make_agenda(admin_client, "A", "B", "C")
    a, b, c = items_of(agenda)
    for number, title in ((a, "a"), (c, "c")):
        ok(add_note(admin_client, agenda, number, title), 201)
    call(queries.move_item_documents, a, b)
    assert [sql("SELECT agenda_item_id FROM agenda_documents WHERE title = %s", t)[0] for t in ("a", "c")] == [b, c]


def test_a_published_agenda_is_not_published_again(admin_client):
    from app.modules.agendas import queries

    due, done = make_agenda(admin_client)["id"], published(admin_client)
    sql("UPDATE agendas SET scheduled_publish_at = now() - interval '1 minute' WHERE id IN (%s, %s)", due, done)
    assert call(queries.lock_agendas_to_publish) == [due]


def test_meetings_are_listed_from_the_first_day_until_the_day_before_the_end(admin_client):
    from app.modules.agendas import queries

    for day in ("2027-02-28", "2027-03-01", "2027-03-31", "2027-04-01"):
        agenda = make_agenda(admin_client, meeting_date=day)["id"]
        finalize(admin_client, agenda)
    found = call(queries.public_meetings_between, date(2027, 3, 1), date(2027, 4, 1))
    assert [str(m.meeting_date) for m in found] == ["2027-03-01", "2027-03-31"]


# ------------------------------------------------------------------ files on proposals


@pytest.fixture()
def member(api_app):
    return staff(api_app, "agendas.submit", role="council_member")


def propose(member, title) -> int:
    return ok(member.post(PROPOSALS, json={"title": title}), 201)["id"]


def attach(member, proposal):
    return member.post(f"{PROPOSALS}/{proposal}/documents", files={"file": ("map.txt", b"Map")})


def accept(admin, proposal):
    agenda = make_agenda(admin)
    ok(admin.post(f"{PROPOSALS}/{proposal}/accept", json={"agenda_id": agenda["id"]}))


def test_each_proposal_has_its_own_room_for_files(member, monkeypatch):
    monkeypatch.setattr("app.modules.agendas.submission_documents._MAX_DOCS_PER_SUBMISSION", 2)
    full, empty = propose(member, "Crosswalk"), propose(member, "Bench")
    for _ in range(2):
        ok(attach(member, full), 201)
    assert attach(member, full).status_code == 429
    ok(attach(member, empty), 201)


def test_accepting_a_proposal_takes_only_its_own_files(admin_client, member):
    mine, other = propose(member, "Crosswalk"), propose(member, "Bench")
    for proposal in (mine, other):
        ok(attach(member, proposal), 201)
    accept(admin_client, mine)
    assert sql("SELECT reviewed_at FROM council_submission_documents WHERE submission_id = %s", other)[0] is None
    assert sql("SELECT count(*) FROM agenda_documents")[0] == 1


def test_a_late_file_removed_while_it_is_being_approved_is_not_attached(admin_client, member, monkeypatch):
    from app.modules.agendas import submission_documents

    proposal = propose(member, "Crosswalk")
    accept(admin_client, proposal)
    number = ok(attach(member, proposal), 201)["id"]
    copy = submission_documents.copy_submission_doc_object

    def remove_first(*args):
        key = copy(*args)
        sql("DELETE FROM council_submission_documents WHERE id = %s", number)
        return key

    monkeypatch.setattr(submission_documents, "copy_submission_doc_object", remove_first)
    assert admin_client.post(f"{PROPOSALS}/{proposal}/documents/{number}/approve").status_code == 404
    assert sql("SELECT count(*) FROM agenda_documents")[0] == 0


def test_staff_read_the_comments_of_the_agenda_they_opened(admin_client, applicant_client):
    first, second = published(admin_client), published(admin_client)
    ok(comment(applicant_client, first, "About the first"), 201)
    ok(comment(applicant_client, second, "About the second"), 201)
    assert [c["body"] for c in ok(admin_client.get(f"/api/agendas/{first}/comments"))] == ["About the first"]


def test_a_file_is_opened_only_through_its_own_agenda(admin_client):
    mine, other = make_agenda(admin_client, "Item"), make_agenda(admin_client, "Item")
    ok(add_note(admin_client, mine, items_of(mine)[0]), 201)
    number = sql("SELECT id FROM agenda_documents")[0]
    assert admin_client.get(f"/api/agendas/{mine['id']}/documents/{number}/download").status_code == 200
    assert admin_client.get(f"/api/agendas/{other['id']}/documents/{number}/download").status_code == 404


def test_going_back_to_the_made_packet_leaves_the_uploads_of_other_agendas(admin_client):
    first, second = make_agenda(admin_client)["id"], make_agenda(admin_client)["id"]
    sql("UPDATE agendas SET uploaded_packet_name = 'packet.pdf', uploaded_packet_key = 'agendas/' || id || '/packet.pdf'")
    ok(agree(admin_client, "DELETE", f"/api/agendas/{first}/packet-pdf"))
    assert [sql("SELECT uploaded_packet_name FROM agendas WHERE id = %s", n)[0] for n in (first, second)] == ["", "packet.pdf"]


def test_one_agendas_comments_do_not_use_up_the_room_on_another(admin_client, applicant_client):
    full, other = published(admin_client), published(admin_client)
    add_comments(full, 200)
    assert comment(applicant_client, full).status_code == 429
    ok(comment(applicant_client, other), 201)
