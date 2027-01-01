
"""A change or a look-up reaches the meeting, item or template it names, and no other."""

import pytest

from app.values.civic_time import city_today
from app.db import pool
from tests.support.accounts import make_user, sign_in
from tests.support.agendas import COMING, finalize, get_agenda, make_agenda
from tests.support.mailbox import working_mail
from tests.support.payments import ok, sql
from tests.support.rows import add_row, column

URL = "/api/agendas"


def test_using_a_recurring_item_moves_only_its_own_due_date(admin_client):
    def add(title, **fields):
        listed = ok(admin_client.post(f"{URL}/backlog", json={"title": title, **fields}), 201)
        return next(i for i in listed if i["title"] == title)["id"]

    monthly = add("Water report", recurrence="monthly", target_date="2027-03-01")
    other = add("Salt order", target_date="2027-06-15")
    meeting = make_agenda(admin_client, meeting_date="2027-03-01")
    ok(admin_client.post(f"{URL}/backlog/{monthly}/assign", json={"target_agenda_id": meeting["id"]}))
    assert sql("SELECT target_date::text FROM agenda_items WHERE id = %s", other) == ("2027-06-15",)


def test_moving_an_item_to_the_backlog_leaves_the_others_on_the_agenda(admin_client):
    agenda = make_agenda(admin_client, "Paving", "Parks")
    other = make_agenda(admin_client, "Salt")
    ok(admin_client.post(f"{URL}/{agenda['id']}/items/{agenda['items'][0]['id']}/move-to-backlog"))
    assert [i["title"] for i in get_agenda(admin_client, agenda["id"])["items"]] == ["Parks"]
    assert [i["title"] for i in get_agenda(admin_client, other["id"])["items"]] == ["Salt"]


def test_the_email_about_an_accepted_proposal_names_the_meeting_it_is_on(admin_client, monkeypatch):
    waiting = working_mail(monkeypatch)
    make_agenda(admin_client, title="Winter meeting", meeting_date="2027-01-05")
    meeting = make_agenda(admin_client, title="Spring meeting", meeting_date="2027-04-06")
    member = make_user("council_member", email="member@example.com")
    sql("""UPDATE users SET permissions = '["agendas.submit"]'::jsonb WHERE id = %s RETURNING id""", member["id"])
    proposal = ok(sign_in(member["username"]).post(f"{URL}/council/submissions", json={"title": "Crosswalk"}), 201)["id"]
    ok(admin_client.post(f"{URL}/council/submissions/{proposal}/accept", json={"agenda_id": meeting["id"]}))
    [body] = [b for _, subject, b in waiting() if "Proposal Accepted" in subject]
    assert "Spring meeting (City Council, 6 Apr 2027)" in body


def test_a_proposal_may_ask_for_a_meeting_today(admin_client):
    with pool.connection() as conn:
        today = city_today(conn).isoformat()
    ok(admin_client.post(f"{URL}/council/submissions", json={"title": "Crosswalk", "target_date": today}), 201)


def test_signing_up_to_speak_at_one_meeting_does_not_bar_the_next(admin_client, anon_client):
    meetings = [make_agenda(admin_client, "Paving", meeting_date=COMING)["id"] for _ in range(2)]
    for meeting in meetings:
        finalize(admin_client, meeting)
    for meeting in meetings:
        ok(anon_client.post(f"{URL}/public/{meeting}/speakers", json={"speaker_name": "Pat Doe", "email": "pat@example.com"}), 201)


@pytest.mark.parametrize("over", ["completed", "skipped", "cancelled"])
def test_a_speaker_whose_turn_is_over_may_sign_up_again(admin_client, anon_client, over):
    meeting = make_agenda(admin_client, "Paving", meeting_date=COMING)["id"]
    finalize(admin_client, meeting)

    def sign_up():
        return anon_client.post(f"{URL}/public/{meeting}/speakers", json={"speaker_name": "Pat Doe", "email": "pat@example.com"})

    ok(sign_up(), 201)
    assert sign_up().status_code == 409
    sql("UPDATE agenda_speakers SET status = %s WHERE agenda_id = %s RETURNING id", over, meeting)
    ok(sign_up(), 201)


def test_a_document_template_does_not_clash_with_its_own_name(admin_client):
    made = ok(admin_client.post(f"{URL}/doc-templates", json={"name": "Street closing", "body_template": "A"}), 201)["id"]
    renamed = ok(admin_client.patch(f"{URL}/doc-templates/{made}", json={"name": "STREET CLOSING"}))
    assert (renamed["name"], renamed["body_template"]) == ("STREET CLOSING", "A")
    other = ok(admin_client.post(f"{URL}/doc-templates", json={"name": "Parade", "body_template": "B"}), 201)["id"]
    assert admin_client.patch(f"{URL}/doc-templates/{other}", json={"name": "Street Closing"}).status_code == 409
    listed = {t["id"]: t["name"] for t in ok(admin_client.get(f"{URL}/doc-templates"))}
    assert (listed[made], listed[other]) == ("STREET CLOSING", "Parade")


def proposals_with_files():
    """Two proposals, each with a file to keep and one that was declined. Gives the ID of each."""
    ids = []
    for name in ("mine", "theirs"):
        proposal = sql("INSERT INTO council_submissions (title) VALUES (%s) RETURNING id", name)[0]
        for status in ("pending", "declined"):
            sql("INSERT INTO council_submission_documents (submission_id, title, filename, content_type, size_bytes, sha256, object_key, "
                "approval_status) VALUES (%s, %s, %s, 'application/pdf', 1, '', '', %s)", proposal, status, f"{name}-{status}.pdf", status)
        ids.append(proposal)
    return ids


@pytest.mark.parametrize("which", ["files_to_copy", "files_to_attach"])
def test_an_accepted_proposal_brings_its_own_files_without_the_declined_ones(api_client, which):
    from app.modules.agendas import submission_queries

    mine, theirs = proposals_with_files()
    with pool.connection() as conn:
        found = [[row["filename"] for row in getattr(submission_queries, which)(conn, proposal)] for proposal in (mine, theirs)]
    assert found == [["mine-pending.pdf"], ["theirs-pending.pdf"]]


def test_a_comment_names_an_item_only_of_its_own_meeting(admin_client):
    from app.modules.agendas.comment_queries import item_commented_on

    meeting, other = make_agenda(admin_client, "Paving"), make_agenda(admin_client, "Salt")
    with pool.connection() as conn:
        assert item_commented_on(conn, meeting["id"], meeting["items"][0]["id"])["title"] == "Paving"
        assert item_commented_on(conn, meeting["id"], other["items"][0]["id"]) is None


def test_a_file_is_deleted_only_through_the_item_it_is_on(admin_client):
    from app.modules.agendas.item_document_queries import delete_document

    agenda = make_agenda(admin_client, "Paving", "Parks")
    paving, parks = (item["id"] for item in agenda["items"])
    file = sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
               "VALUES (%s, 1, 'Map', 'map.pdf', 'application/pdf', 1, '', 'k') RETURNING id", paving)[0]
    with pool.connection() as conn:
        assert delete_document(conn, agenda["id"], paving, file + 1) is None
        assert delete_document(conn, agenda["id"], parks, file) is None
        assert delete_document(conn, agenda["id"] + 1, paving, file) is None  # not an item of that meeting
        assert delete_document(conn, agenda["id"], paving, file)["filename"] == "map.pdf"


def test_an_ordinance_number_and_a_section_go_to_one_item_of_one_meeting(admin_client):
    from app.modules.agendas.item_queries import set_ordinance_number, set_section

    agenda = make_agenda(admin_client, "Paving", "Parks")
    paving, parks = (item["id"] for item in agenda["items"])
    with pool.connection() as conn:
        set_section(conn, paving, "Old Business")
        set_ordinance_number(conn, agenda["id"], paving, "2027-1")
        set_ordinance_number(conn, agenda["id"] + 1, parks, "2027-2")  # not an item of that meeting
    stored = [tuple(sql("SELECT section = 'Old Business', ordinance_number FROM agenda_items WHERE id = %s", item)) for item in (paving, parks)]
    assert stored == [(True, "2027-1"), (False, "")]


def test_only_an_item_in_the_backlog_can_be_locked_as_one(admin_client):
    from app.modules.agendas.backlog_queries import item_recurrence, lock_item_recurrence

    on_agenda = make_agenda(admin_client, "Paving")["items"][0]["id"]
    waiting = sql("INSERT INTO agenda_items (position, title) VALUES (1, 'Salt') RETURNING id")[0]
    with pool.connection() as conn:
        for look in (item_recurrence, lock_item_recurrence):
            assert look(conn, on_agenda) is None
            assert look(conn, waiting)["recurrence"] == "none"


@pytest.mark.parametrize("key", ["budget", "1a", "\u00b2", ""])
def test_a_link_without_a_number_has_no_preview(api_client, key):
    from app.modules.agendas.pages import preview_agenda
    from app.modules.communications.parts import preview_form, preview_notice

    with pool.connection() as conn:
        assert [preview(conn, key) for preview in (preview_agenda, preview_form, preview_notice)] == [None, None, None]


def test_a_file_is_decided_on_only_through_its_own_proposal(api_client):
    from app.modules.agendas import submission_queries

    mine, theirs = proposals_with_files()
    file = sql("SELECT id FROM council_submission_documents WHERE filename = 'mine-pending.pdf'")[0]
    with pool.connection() as conn:
        for look in (submission_queries.document_to_approve, submission_queries.lock_document_to_decline):
            assert look(conn, mine, file)["filename"] == "mine-pending.pdf"
            assert look(conn, theirs, file) is None


@pytest.mark.parametrize("look_up", ["submission_taking_files", "lock_submission_to_edit", "lock_submission_to_accept", "lock_submission_to_remove"])
def test_a_proposal_is_found_by_its_id(api_client, look_up):
    from app.modules.agendas import submission_queries

    people = [make_user("council_member") for _ in range(2)]
    proposals = [sql("INSERT INTO council_submissions (title, submitted_by) VALUES ('Crosswalk', %s) RETURNING id", p["id"])[0] for p in people]
    with pool.connection() as conn:
        found = [getattr(submission_queries, look_up)(conn, proposal)["submitted_by"] for proposal in proposals]
    assert found == [person["id"] for person in people]


def test_what_is_known_of_a_proposal_and_its_sender_is_their_own(api_client):
    from app.modules.agendas import submission_queries as queries

    people = [make_user("council_member") for _ in range(2)]
    add = "INSERT INTO council_submissions (title, submitted_by, status) VALUES ('Crosswalk', %s, %s) RETURNING id"
    waiting, declined = (sql(add, person["id"], status)[0] for person, status in zip(people, ("pending", "declined"), strict=True))
    mine, _ = proposals_with_files()
    with pool.connection() as conn:
        assert [queries.account_email(conn, person["id"]) for person in people] == [person["email"] for person in people]
        assert [queries.count_pending_submissions(conn, person["id"]) for person in people] == [1, 0]
        assert [queries.submission_status(conn, proposal) for proposal in (waiting, declined)] == ["pending", "declined"]
        assert [queries.count_submission_documents(conn, proposal) for proposal in (waiting, mine)] == [0, 2]


def test_deleting_a_proposal_deletes_the_contents_of_its_own_files(api_client):
    from app.modules.agendas.submission_queries import submission_file_keys

    mine, theirs = proposals_with_files()
    sql("UPDATE council_submission_documents SET object_key = filename")
    with pool.connection() as conn:
        assert [sorted(submission_file_keys(conn, n)) for n in (mine, theirs)] == [["mine-declined.pdf", "mine-pending.pdf"], ["theirs-declined.pdf", "theirs-pending.pdf"]]


def test_the_text_of_a_meeting_is_its_own(api_client):
    from app.modules.agendas.submission_queries import body_of_agenda, title_body_and_day

    meetings = [sql("INSERT INTO agendas (title, body, meeting_date) VALUES (%s, %s, '2027-03-01') RETURNING id", f"Title {n}", f"Body {n}")[0]
                for n in range(2)]
    with pool.connection() as conn:
        assert [body_of_agenda(conn, meeting) for meeting in meetings] == ["Body 0", "Body 1"]
        assert [title_body_and_day(conn, meeting)["title"] for meeting in meetings] == ["Title 0", "Title 1"]


def test_one_of_two_files_of_a_proposal_is_decided_on(api_client):
    from app.modules.agendas import submission_queries

    mine, _ = proposals_with_files()
    names = ("mine-pending.pdf", "mine-declined.pdf")
    files = [sql("SELECT id FROM council_submission_documents WHERE filename = %s", name)[0] for name in names]
    with pool.connection() as conn:
        for look in (submission_queries.document_to_approve, submission_queries.lock_document_to_decline):
            assert [look(conn, mine, file)["filename"] for file in files] == list(names)


def three_files(client):
    """(agenda, item, file) for two items of one agenda, and for the item of another."""
    from app.modules.agendas.item_document_queries import insert_document

    one, other = make_agenda(client, "Paving", "Parks"), make_agenda(client, "Salt")
    places = [(one["id"], one["items"][0]["id"]), (one["id"], one["items"][1]["id"]), (other["id"], other["items"][0]["id"])]
    with pool.connection() as conn:
        return [(*place, insert_document(conn, {
            "agenda_item_id": place[1], "position": 1, "title": f"File {n}", "filename": f"{n}.pdf", "content_type": "application/pdf",
            "size_bytes": 1, "sha256": "", "object_key": f"key-{n}"})) for n, place in enumerate(places)]


def test_a_file_is_found_only_on_its_own_item_and_agenda(admin_client):
    from app.modules.agendas.item_document_queries import document_of_item, lock_document

    files = three_files(admin_client)
    agenda, item, file = files[0]
    with pool.connection() as conn:
        for find in (document_of_item, lock_document):
            assert [find(conn, *asked)["id"] for asked in files] == [asked[2] for asked in files]
            for wrong in ((agenda, item, files[1][2]), (agenda, files[1][1], file), (files[2][0], item, file)):
                assert find(conn, *wrong) is None


def test_copying_or_archiving_an_item_takes_only_its_own_files(admin_client):
    from app.modules.agendas.item_document_queries import documents_to_archive, documents_to_copy

    files = three_files(admin_client)
    with pool.connection() as conn:
        for taken in (documents_to_copy, documents_to_archive):
            assert [[row["title"] for row in taken(conn, item)] for _, item, _ in files] == [["File 0"], ["File 1"], ["File 2"]]


def test_a_new_version_replaces_only_its_own_file(admin_client):
    from app.modules.agendas.item_document_queries import replace_document_file

    with pool.connection() as conn:
        replace_document_file(conn, three_files(admin_client)[1][2], object_key="new", size_bytes=2, sha256="")
    assert column("agenda_documents", "object_key") == ["key-0", "new", "key-2"]


def test_a_title_and_the_sizes_of_pdfs_are_those_of_the_one_asked_for(admin_client):
    from app.modules.agendas.queries import finalized_agenda_list, item_title

    meetings = [make_agenda(admin_client, title) for title in ("Paving", "Salt")]
    for size, meeting in enumerate(meetings, 1):
        finalize(admin_client, meeting["id"])
        sql("DELETE FROM agenda_pdf_sizes WHERE agenda_id = %s", meeting["id"])
        sql("INSERT INTO agenda_pdf_sizes (agenda_id, kind, size_bytes) VALUES (%s, 'agenda', %s)", meeting["id"], size)
    with pool.connection() as conn:
        assert [item_title(conn, meeting["items"][0]["id"]) for meeting in meetings] == ["Paving", "Salt"]
        sizes = {row["id"]: row["pdf_sizes"] for row in finalized_agenda_list(conn, 10, 0)}
    assert sizes == {meeting["id"]: {"agenda": size} for size, meeting in enumerate(meetings, 1)}


def test_only_council_members_are_offered_for_the_roll_call(api_client):
    from app.modules.agendas.queries import council_usernames, member_accounts

    member, former, clerk = make_user("council_member"), make_user("council_member"), make_user("non_admin_staff")
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", former["id"])
    add_row("council_submissions", title="From before names were kept")
    with pool.connection() as conn:
        assert council_usernames(conn) == [member["username"]]
        known = {row["sign_in_name"] for row in member_accounts(conn)}
    assert known == {member["username"], former["username"]} and clerk["username"] not in known


def test_the_days_of_a_board_leave_out_a_meeting_without_a_date(api_client):
    from app.modules.agendas.queries import meeting_days

    add_row("agendas", title="Undated", body="City Council")
    with pool.connection() as conn:
        assert meeting_days(conn, "City Council") == set()


def test_a_decided_proposal_waits_for_staff_only_while_a_file_of_it_does(api_client):
    from app.modules.agendas.queries import submissions_to_review

    pending, _decided, with_file = (add_row("council_submissions", title=title, status=status) for title, status in (
        ("Crosswalk", "pending"), ("Bench", "declined"), ("Lamp", "accepted")))
    add_row("council_submission_documents", submission_id=with_file, title="Plan", filename="plan.pdf", content_type="application/pdf",
            size_bytes=1, sha256="", object_key="k", approval_status="pending")
    with pool.connection() as conn:
        assert {row["id"] for row in submissions_to_review(conn, 10, 0)} == {pending, with_file}
