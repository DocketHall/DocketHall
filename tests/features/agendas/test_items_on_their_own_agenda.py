"""An item, a proposal or a file is found and changed only where it is, and a meeting only answers for itself."""

from datetime import date

import pytest

from app.db import pool
from tests.support.accounts import make_user
from tests.support.agendas import make_agenda
from tests.support.payments import sql
from tests.support.rows import add_row, column


@pytest.fixture()
def places(admin_client):
    """(agenda, item) for one item on each of two agendas, alike but for their names and days."""
    made = [make_agenda(admin_client, f"Item {n}", title=f"Meeting {n}", meeting_date=f"2090-03-0{n}") for n in (1, 2)]
    return [(agenda["id"], agenda["items"][0]["id"]) for agenda in made]


def call(function, *args, **kwargs):
    with pool.connection() as conn:
        return function(conn, *args, **kwargs)


def is_free(table, row_id) -> bool:
    return sql(f"SELECT 1 FROM {table} WHERE id = %s FOR UPDATE SKIP LOCKED", row_id) is not None


@pytest.mark.parametrize("name", ["is_on_agenda", "lock_item", "title_on_agenda", "lock_item_title", "lock_item_to_change",
                                  "lock_item_and_meeting", "item_to_archive"])
def test_an_item_is_found_only_on_its_own_agenda(places, name):
    from app.modules.agendas import item_queries

    find = getattr(item_queries, name)
    (agenda, item), (other, others_item) = places
    assert all(call(find, *place) for place in places)
    assert not call(find, agenda, others_item) and not call(find, other, item)


def test_what_is_asked_about_an_agenda_is_its_own(places):
    from app.modules.agendas import item_queries

    ids = [agenda for agenda, _ in places]
    sql("UPDATE agendas SET minutes_status = 'approved', body = 'Planning Commission' WHERE id = %s", ids[1])
    assert [call(item_queries.agenda_title, n)["title"] for n in ids] == ["Meeting 1", "Meeting 2"]
    assert [call(item_queries.agenda_body, n)["body"] for n in ids] == ["City Council", "Planning Commission"]
    assert [call(item_queries.agenda_date, n)["meeting_date"] for n in ids] == [date(2090, 3, 1), date(2090, 3, 2)]
    assert [call(item_queries.lock_agenda_state, n)["minutes_status"] == "approved" for n in ids] == [False, True]


def test_moving_an_item_locks_only_the_two_agendas(places):
    from app.modules.agendas.item_queries import lock_two_agendas

    apart = add_row("agendas", title="Third")
    with pool.connection() as conn, conn.transaction():
        lock_two_agendas(conn, places[0][0], places[1][0])
        assert [is_free("agendas", n) for n in (places[0][0], places[1][0], apart)] == [False, False, True]


@pytest.mark.parametrize("name", ["set_ordinance_number", "mark_adopted"])
def test_an_ordinance_number_goes_to_its_own_item(places, name):
    from app.modules.agendas import item_queries

    (agenda, item), (other, others_item) = places
    give = getattr(item_queries, name)
    call(give, agenda, others_item, "2090-9")
    assert column("agenda_items", "ordinance_number") == ["", ""]
    call(give, other, others_item, "2090-1")
    assert column("agenda_items", "ordinance_number") == ["", "2090-1"]


def test_the_order_of_the_items_is_worked_out_within_one_agenda(places):
    from app.modules.agendas.item_queries import item_ids_in_order, lock_section_items, neighbor_item, section_item_ids
    from app.modules.agendas.queries import section_end

    (agenda, item), (other, others_item) = places
    sql("UPDATE agenda_items SET section = 'Roads', position = 1 WHERE id = %s", item)
    sql("UPDATE agenda_items SET section = 'Roads', position = 2 WHERE id = %s", others_item)
    parks = add_row("agenda_items", agenda_id=agenda, position=5, title="Parks", section="Parks")
    assert call(neighbor_item, agenda, 1, "down")["id"] == parks
    assert call(neighbor_item, other, 2, "up") is None
    assert call(item_ids_in_order, agenda) == [item, parks]
    assert call(section_item_ids, agenda, "Roads") == [row["id"] for row in call(lock_section_items, agenda, "Roads")] == [item]
    assert tuple(call(section_end, agenda, "roads")) == ("Roads", 1)


def test_deleting_an_item_deletes_only_that_one(places):
    from app.modules.agendas.queries import delete_item

    (agenda, item), (_, others_item) = places
    beside = add_row("agenda_items", agenda_id=agenda, position=2, title="Parks")
    assert call(delete_item, others_item, agenda) is None
    assert call(delete_item, item, agenda)["title"] == "Item 1"
    assert column("agenda_items", "id") == [others_item, beside]


def test_an_item_with_another_description_is_no_copy(places):
    from app.modules.agendas.queries import item_is_elsewhere

    agenda, item = places[0]
    asked = {"id": item, "title": "Item 2", "description": "", "presenter": "", "recommended_motion": "", "fiscal_impact": ""}
    assert call(item_is_elsewhere, agenda, asked)
    assert not call(item_is_elsewhere, agenda, {**asked, "description": "Another street"})


def test_the_backlog_counts_positions_apart_from_the_agendas(places):
    from app.modules.agendas.queries import next_backlog_position

    sql("UPDATE agenda_items SET position = 7")
    assert call(next_backlog_position) == 1


def test_files_moved_to_an_item_come_after_those_it_has(places):
    from app.modules.agendas.item_document_queries import insert_document
    from app.modules.agendas.queries import move_item_documents

    (agenda, item), (_, others_item) = places
    third = add_row("agenda_items", agenda_id=agenda, position=2, title="Parks")
    for place, position in ((item, 1), (others_item, 1), (third, 9)):
        call(insert_document, {"agenda_item_id": place, "position": position, "title": "Plan", "filename": "plan.pdf",
                               "content_type": "application/pdf", "size_bytes": 1, "sha256": "", "object_key": "k"})
    call(move_item_documents, item, others_item)
    assert column("agenda_documents", "agenda_item_id") == [others_item, others_item, third]
    assert column("agenda_documents", "position") == [2, 1, 9]


def test_only_items_with_a_roll_call_are_read_for_the_last_ones(places):
    from app.modules.agendas.queries import recent_roll_calls

    sql("""UPDATE agenda_items SET minutes_roll_call = '[{"name": "Pat", "vote": "aye"}]' WHERE id = %s""", places[0][1])
    assert call(recent_roll_calls) == [[{"name": "Pat", "vote": "aye"}]]


def test_the_city_gathers_on_the_days_asked_for_unless_a_meeting_is_cancelled(places):
    from app.modules.agendas.queries import gatherings_between

    add_row("agendas", title="Cancelled", meeting_date="2090-03-02", cancelled_at="2090-02-01")
    add_row("agendas", title="Later", meeting_date="2090-03-03")

    def titles(first, last):
        return [found.title for found in call(gatherings_between, first, last)]

    assert titles(date(2090, 3, 2), date(2090, 3, 2)) == ["Meeting 2"]
    assert titles(date(2090, 3, 2), None) == ["Meeting 2", "Later"]


def test_a_file_of_a_proposal_is_opened_by_its_own_number(api_client):
    from app.modules.agendas.queries import submission_document, submissions_to_review

    bench, lamp = (add_row("council_submissions", title=title, status="accepted") for title in ("Bench", "Lamp"))
    files = [add_row("council_submission_documents", submission_id=lamp, title="Plan", filename=f"{n}.pdf", content_type="application/pdf",
                     size_bytes=1, sha256="", object_key=f"key-{n}", approval_status=status) for n, status in enumerate(("approved", "pending"))]
    assert [call(submission_document, lamp, n)["filename"] for n in files] == ["0.pdf", "1.pdf"]
    assert call(submission_document, bench, files[0]) is None
    assert [row["id"] for row in call(submissions_to_review, 10, 0)] == [lamp]


def test_a_file_of_the_packet_is_opened_by_its_own_number(places):
    from app.modules.agendas.item_document_queries import insert_document
    from app.modules.agendas.meeting_queries import packet_attachment

    (agenda, item), (other, _) = places
    files = [call(insert_document, {"agenda_item_id": item, "position": n, "title": "Plan", "filename": f"{n}.pdf", "content_type": "application/pdf",
                                    "size_bytes": 1, "sha256": "", "object_key": f"key-{n}"}) for n in range(2)]
    assert [call(packet_attachment, agenda, n)["filename"] for n in files] == ["0.pdf", "1.pdf"]
    assert call(packet_attachment, other, files[0]) is None


def test_a_comment_is_decided_on_and_deleted_by_its_own_number_and_agenda(places):
    from app.modules.agendas.comment_queries import delete_comment, set_comment_status

    (agenda, _), (other, _) = places
    first, second = (add_row("agenda_public_comments", agenda_id=agenda, author_name="Pat", body="Yes", status="hidden") for _ in range(2))
    assert not call(set_comment_status, other, second, "approved")
    assert call(set_comment_status, agenda, second, "approved")
    assert column("agenda_public_comments", "status") == ["hidden", "approved"]
    assert call(delete_comment, other, second) is None
    assert call(delete_comment, agenda, second)
    assert column("agenda_public_comments", "id") == [first]


def test_only_the_agenda_that_is_written_to_is_locked(places):
    from app.modules.agendas import comment_queries, meeting_queries

    for lock in (comment_queries.lock_agenda, meeting_queries.lock_agenda_row):
        with pool.connection() as conn, conn.transaction():
            lock(conn, places[1][0])
            assert [is_free("agendas", agenda) for agenda, _ in places] == [True, False]


def test_a_proposal_is_a_repeat_only_of_ones_own_that_still_waits(api_client):
    from app.modules.agendas.queries import pending_submission_titled

    pat, kim = (make_user("council_member")["id"] for _ in range(2))
    mine = add_row("council_submissions", title="Bench", submitted_by=pat)
    add_row("council_submissions", title="Bench", submitted_by=kim)
    add_row("council_submissions", title="Lamp", submitted_by=pat, status="declined")
    assert call(pending_submission_titled, pat, "bench")["id"] == mine
    assert call(pending_submission_titled, pat, "Lamp") is None


def test_a_published_meeting_is_shown_by_its_own_number_once_it_has_a_date(places):
    from app.modules.agendas.queries import find_public_meeting

    sql("UPDATE agendas SET finalized_at = now()")
    undated = add_row("agendas", title="Undated", finalized_at="2090-01-01")
    assert [call(find_public_meeting, agenda).id for agenda, _ in places] == [agenda for agenda, _ in places]
    assert call(find_public_meeting, undated) is None
