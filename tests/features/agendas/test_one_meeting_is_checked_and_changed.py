"""What is checked, numbered or marked for one meeting, item or file leaves the others out of it."""

import pytest

from app.db import pool
from app.modules.agendas import helpers
from app.refusals import Refusal
from tests.support.agendas import make_agenda
from tests.support.payments import sql
from tests.support.rows import add_row, column


@pytest.fixture()
def meetings(admin_client):
    """(agenda, item) for two items of one agenda and one of another."""
    one, other = make_agenda(admin_client, "Paving", "Salt"), make_agenda(admin_client, "Parks")
    return [(one["id"], one["items"][0]["id"]), (one["id"], one["items"][1]["id"]), (other["id"], other["items"][0]["id"])]


def call(function, *args, **kwargs):
    with pool.connection() as conn:
        return function(conn, *args, **kwargs)


def attach(item, filename, **fields) -> int:
    return add_row("agenda_documents", **{"agenda_item_id": item, "position": 1, "title": filename, "filename": filename,
                                          "content_type": "application/octet-stream", "size_bytes": 1, "sha256": "", "object_key": filename, **fields})


def test_an_item_that_leaves_its_meeting_loses_only_its_own_outcome(meetings):
    sql("UPDATE agenda_items SET minutes_action = 'Passed ' || title")
    assert call(helpers.clear_item_minutes, meetings[1][1]) == "Recorded outcome cleared on move. Action: Passed Salt"
    assert column("agenda_items", "minutes_action") == ["Passed Paving", "", "Passed Parks"]


@pytest.mark.parametrize("public", [True, False])
def test_only_the_meeting_that_changed_is_marked_as_changed(meetings, public):
    sql("UPDATE agendas SET updated_at = '2001-01-01', finalized_at = CASE WHEN %s THEN now() END", public)
    call(helpers.touch_agenda, meetings[2][0])
    assert [at.year == 2001 for at in column("agendas", "updated_at")] == [True, False]
    assert [bool(at) for at in column("agendas", "amended_at")] == [False, public]


def test_a_recording_is_checked_for_its_own_meeting(meetings):
    sql("UPDATE agendas SET media_url = 'https://example.com/v', media_type = 'video' WHERE id = %s", meetings[2][0])
    call(helpers.require_media_accessibility, meetings[0][0])
    with pytest.raises(Refusal):
        call(helpers.require_media_accessibility, meetings[2][0])


def test_pictures_without_a_description_are_those_of_the_meeting_and_items_asked_about(meetings):
    for (_, item), name in zip(meetings, ("a.png", "b.jpg", "c.png"), strict=True):
        attach(item, name)
    attach(meetings[0][1], "text.docx", position=2)
    (one, paving), _, (other, _) = meetings

    def missing(*asked):
        return [row["title"] for row in call(helpers.images_without_description, *asked)]

    assert (missing(one), missing(one, [paving]), missing(other)) == (["a.png", "b.jpg"], ["a.png"], ["c.png"])


def test_the_files_of_one_meeting_are_checked_and_only_those_that_passed_are_marked(meetings, monkeypatch):
    for (_, item), name in zip(meetings, ("a.pdf", "b.pdf", "c.pdf"), strict=True):
        attach(item, name, accessibility_ok=False)
    attach(meetings[0][1], "text.docx", position=2, accessibility_ok=False)
    checked = []

    def check(conn, user, kind, docs, read, reason):
        checked.append([doc["filename"] for doc in docs])
        return [], [docs[0]["id"]]

    monkeypatch.setattr(helpers.pdf_companions, "require_pdfs_ready_to_publish", check)
    (one, _), (_, salt), (other, _) = meetings
    sql("UPDATE agendas SET uploaded_packet_key = 'packet' WHERE id = %s", other)
    for asked in ((one, {}), (one, {}, [salt]), (other, {})):
        call(helpers.require_document_accessibility, *asked)
    assert checked == [["a.pdf", "b.pdf"], ["b.pdf"]]
    assert column("agenda_documents", "accessibility_ok") == [True, True, False, False]


def test_items_and_files_are_numbered_within_their_own_meeting_and_item(meetings):
    sql("UPDATE agenda_items SET position = position + 4")
    for (_, item), name in zip((*meetings, meetings[1]), "abcd", strict=True):
        attach(item, name, position=7)
    call(helpers.renumber_items, meetings[0][0])
    assert column("agenda_items", "position") == [1, 2, 5]
    call(helpers.renumber_docs, meetings[1][1])
    assert column("agenda_documents", "position") == [7, 1, 7, 2]


def test_room_is_made_only_on_the_meeting_that_gets_an_item(meetings):
    (one, _), _, (other, _) = meetings
    sql("UPDATE agenda_items SET title = 'Adjournment', position = 9 WHERE id = %s", meetings[1][1])
    sql("UPDATE agenda_items SET position = 20 WHERE id = %s", meetings[2][1])
    assert call(helpers.next_item_position, one, "", "Trees") == 9
    assert column("agenda_items", "position") == [1, 10, 20]
    sql("UPDATE agenda_items SET section = 'Consent' WHERE id = %s", meetings[0][1])
    assert call(helpers.next_item_position, one, "Consent", "Trees") == 2
    assert column("agenda_items", "position") == [1, 11, 20]
    assert call(helpers.next_item_position, other, "Consent", "Trees") == 21


def test_only_the_meeting_that_gets_an_item_is_locked(meetings):
    with pool.connection() as conn, conn.transaction():
        helpers.next_item_position(conn, meetings[2][0], "", "Trees")
        assert [sql("SELECT 1 FROM agendas WHERE id = %s FOR UPDATE SKIP LOCKED", n) is not None for n in (meetings[0][0], meetings[2][0])] == [True, False]


def test_a_meeting_shows_its_own_items_files_and_history(meetings):
    (one, paving), (_, salt), (other, parks) = meetings
    for item in (paving, salt, parks):
        attach(item, f"{item}.pdf")
    call(helpers.log_agenda_event, other, "Read aloud")
    shown = [call(helpers.load_agenda, n) for n in (one, other)]
    assert [agenda["id"] for agenda in shown] == [one, other]
    assert [[(item["id"], [doc["filename"] for doc in item["documents"]]) for item in agenda["items"]] for agenda in shown] == [
        [(paving, [f"{paving}.pdf"]), (salt, [f"{salt}.pdf"])], [(parks, [f"{parks}.pdf"])]]
    assert ["Read aloud" in [row["action"] for row in agenda["activity_log"]] for agenda in shown] == [False, True]
