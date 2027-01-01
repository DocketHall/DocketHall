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

"""A change or a look-up reaches the permit, parcel or contractor it names, and no other."""

import pytest

from app.db import pool
from app.refusals import Conflict
from tests.support.payments import make_bill, make_permit, ok, sql, uid
from tests.support.permits import make_contractor, set_status
from tests.support.questions import agree
from tests.support.rows import add_row, column


@pytest.fixture()
def two(admin_client, applicant_client):
    """Two permits, the one to change last."""
    return [make_permit(admin_client, applicant_client) for _ in range(2)]


def stored(permit, column):
    return sql(f"SELECT {column} FROM permits WHERE id = %s", permit["id"])[0]


def test_every_change_of_status_follows_the_rules_wherever_it_comes_from(two):
    from app.modules.permits.access import basic_permit
    from app.modules.permits.status.changes import move_permit

    set_status(two[1], "denied")
    with pytest.raises(Conflict), pool.connection() as conn:
        move_permit(conn, basic_permit(conn, two[1]["id"]), "withdrawn", "clerk")
    assert stored(two[1], "status") == "denied"


def test_an_applicant_deletes_only_a_draft(two):
    from app.modules.permits.queries import delete_draft

    sent_in, draft = two
    set_status(draft, "draft")
    with pool.connection() as conn:
        assert delete_draft(conn, sent_in["id"]) is None
        assert delete_draft(conn, draft["id"]) == draft["permit_number"]
    assert stored(sent_in, "permit_number") == sent_in["permit_number"]


def test_a_hearing_marks_only_its_own_permit_as_changed(two):
    from app.modules.permits.review.queries import mark_updated

    sql("UPDATE permits SET updated_at = '2020-01-02'")
    with pool.connection() as conn:
        mark_updated(conn, two[1]["id"])
    assert (stored(two[0], "updated_at").year, stored(two[1], "updated_at").year > 2020) == (2020, True)


def test_a_permit_that_does_not_exist_is_not_locked(two):
    from app.modules.permits.queries import lock_permit

    with pool.connection() as conn:
        assert lock_permit(conn, two[1]["id"])
        assert not lock_permit(conn, max(permit["id"] for permit in two) + 1)


def test_links_are_looked_up_by_permit(admin_client, applicant_client, two):
    from app.modules.permits.queries import count_links, insert_link, permit_to_link

    source, target = two
    apart = make_permit(admin_client, applicant_client)
    with pool.connection() as conn:
        insert_link(conn, source["id"], target["id"], "related", "")
        assert [count_links(conn, permit["id"]) for permit in (source, target, apart)] == [1, 1, 0]
        assert [permit_to_link(conn, permit["id"])["permit_number"] for permit in two] == [permit["permit_number"] for permit in two]


def test_the_staff_list_leaves_out_drafts(two):
    from app.modules.permits.queries import received_permits

    set_status(two[1], "draft")
    with pool.connection() as conn:
        assert [row["id"] for row in received_permits(conn, limit=10, offset=0)] == [two[0]["id"]]


def test_a_search_for_permits_to_link_finds_only_those_that_match(two):
    from app.modules.permits.queries import permits_to_link

    with pool.connection() as conn:
        found = permits_to_link(conn, two[0]["permit_number"], 0, of_everyone=True)
    assert [row["id"] for row in found] == [two[0]["id"]]


def inspection(permit, result="scheduled"):
    return sql("INSERT INTO permit_inspections (permit_id, inspection_type, result) VALUES (%s, 'Final', %s) RETURNING id", permit["id"], result)[0]


def test_inspections_are_counted_and_listed_by_permit(two):
    from app.modules.permits.inspections.queries import count_inspections, waiting_or_passed
    from app.modules.permits.parcels.queries import inspections_of

    other, permit = two
    theirs = inspection(other)
    with pool.connection() as conn:
        assert count_inspections(conn, permit["id"]) == 0
        assert waiting_or_passed(conn, permit["id"], "Final") is None
        assert inspections_of(conn, [permit["id"]]) == []
        assert [row["id"] for row in inspections_of(conn, [other["id"]])] == [theirs]


def parcel(address=""):
    return sql("INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, %s) RETURNING id", f"PAR-{uid()}", address)[0]


def test_a_permit_keeps_the_parcel_it_has_when_another_gets_its_number_or_address(two):
    from app.modules.permits.parcels.property_links import link_permits_to_parcels

    by_number, by_address = two
    linked = parcel()
    number, address = f"PAR-{uid()}", "1 Corrected St"
    sql("UPDATE permits SET property_id = %s, parcel_id = %s WHERE id = %s", linked, number, by_number["id"])
    sql("UPDATE permits SET property_id = %s, parcel_id = '', property_address = %s WHERE id = %s", linked, address, by_address["id"])
    sql("INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, %s)", number, address)
    with pool.connection() as conn:
        link_permits_to_parcels(conn)
    assert (stored(by_number, "property_id"), stored(by_address, "property_id")) == (linked, linked)


def test_a_survey_goes_to_the_parcel_of_its_own_permit(two):
    from app.modules.permits.parcels.property_links import find_or_create_parcel_for_permit

    other, permit = two
    sql("UPDATE permits SET property_id = %s WHERE id = %s", parcel(), other["id"])
    with pool.connection() as conn:
        assert find_or_create_parcel_for_permit(conn, {"id": permit["id"]}) is None
        own = parcel()
        conn.execute("UPDATE permits SET property_id = %s WHERE id = %s", (own, permit["id"]))
        assert find_or_create_parcel_for_permit(conn, {"id": permit["id"]}) == own


def test_a_parcel_counts_only_its_unfinished_permits(two):
    from app.modules.permits.parcels.queries import count_open_permits

    place = parcel()
    sql("UPDATE permits SET property_id = %s", place)
    set_status(two[0], "closed")
    with pool.connection() as conn:
        assert count_open_permits(conn)[place] == 1


def test_a_contractor_finds_only_the_registration_with_their_own_address(admin_client):
    from app.modules.permits.contractors.queries import lock_unclaimed_contractor, unclaimed_contractor

    make_contractor(admin_client, email="other@example.com")
    own = make_contractor(admin_client, email="Pat@example.com")
    with pool.connection() as conn:
        for find in (unclaimed_contractor, lock_unclaimed_contractor):
            assert find(conn, "pat@example.com")["id"] == own["id"]
            assert find(conn, "nobody@example.com") is None


def test_a_new_certificate_replaces_only_the_insurance_of_that_contractor(admin_client):
    from app.modules.permits.contractors.queries import supersede_insurance

    own, other = make_contractor(admin_client)["id"], make_contractor(admin_client)["id"]
    for contractor, category in ((own, "COI"), (own, "Certificate of Insurance"), (own, "License"), (other, "COI")):
        sql("INSERT INTO contractor_documents (contractor_id, doc_category, filename, object_key) VALUES (%s, %s, %s, 'k')",
            contractor, category, f"{'own' if contractor == own else 'other'} {category}")
    with pool.connection() as conn:
        supersede_insurance(conn, own)
    replaced = sql("SELECT array_agg(filename) FROM contractor_documents WHERE is_superseded")[0]
    assert set(replaced) == {"own Certificate of Insurance", "own COI"}


def test_a_permit_was_sent_in_when_its_own_log_says(api_client):
    from app.modules.permits.access import permit_row

    ids = []
    for number, sent_in in (("P-1", "2026-02-02T18:00:00Z"), ("P-2", "2026-03-03T18:00:00Z")):
        ids.append(sql("INSERT INTO permits (permit_number, status) VALUES (%s, 'submitted') RETURNING id", number)[0])
        sql("INSERT INTO permit_activity_log (permit_id, action, created_at) VALUES (%s, 'Submitted', %s)", ids[-1], sent_in)
    with pool.connection() as conn:
        assert [permit_row(conn, permit)["submitted_at"].month for permit in ids] == [2, 3]


def test_a_new_calculation_replaces_only_the_fees_of_its_own_permit(two):
    from app.modules.permits.fees.totals import remove_superseded_fees

    other, permit = two
    for charged in (other, permit):
        add_row("permit_fee_entries", permit_id=charged["id"], entry_type="fee", description="Plan Review Fee (65%)", amount_cents=charged["id"])
    with pool.connection() as conn:
        removed = [row["amount_cents"] for row in remove_superseded_fees(conn, permit["id"], "clerk") if row["description"].startswith("Plan")]
    assert removed == [permit["id"]]
    left = sql("SELECT array_agg(permit_id) FROM permit_fee_entries WHERE description LIKE 'Plan Review%%'")[0]
    assert left == [other["id"]]


def test_only_what_is_required_and_not_done_is_missing():
    from app.modules.permits.loading import _missing

    items = [{"name": f"{required} {done}", "required": required, "done": done} for required in (True, False) for done in (True, False)]
    assert _missing(items) == ["True False"]


def test_a_listed_fee_is_left_to_assess_only_while_none_is_charged():
    from app.modules.permits.loading import _unassessed_fee

    def left(entries=(), **over):
        permit = {"status": "submitted", "payment_status": "unpaid", "fee_amount_cents": 0, "permit_use_id": 7, **over}
        return _unassessed_fee(permit, list(entries), {7: "$50.00"}, None)

    assert left() == left([{"entry_type": "escrow"}]) == "$50.00"
    assert left([{"entry_type": "fee"}]) == left(fee_amount_cents=5000) == left(payment_status="waived") == left(status="draft") == ""


def test_a_permit_without_a_quoted_fee_gets_no_entry_for_it():
    from app.modules.permits.fees.totals import with_quoted_fee

    assert with_quoted_fee([], 0, "unpaid") == with_quoted_fee([], None, "unpaid") == []
    assert [entry["amount_cents"] for entry in with_quoted_fee([], 500, "unpaid")] == [500]


def test_deleting_a_permit_leaves_the_others(two):
    from app.modules.permits.queries import delete_permit

    with pool.connection() as conn:
        assert delete_permit(conn, two[1]["id"]) == two[1]["permit_number"]
    assert stored(two[0], "permit_number") == two[0]["permit_number"]


def test_notes_and_messages_belong_to_one_permit(two):
    from app.modules.permits.queries import count_messages
    from app.modules.permits.review.queries import set_planning_data, set_review_notes

    other, permit = two
    sql("INSERT INTO permit_messages (permit_id, body) VALUES (%s, 'Hello')", other["id"])
    before = stored(other, "review_notes")
    with pool.connection() as conn:
        set_review_notes(conn, permit["id"], "Needs a survey")
        set_planning_data(conn, permit["id"], {"zone": "R-1"})
        assert count_messages(conn, other["id"]) == count_messages(conn, permit["id"]) + 1
    assert (stored(permit, "review_notes"), stored(other, "review_notes")) == ("Needs a survey", before)
    assert (stored(permit, "planning_data") == {"zone": "R-1"}, stored(other, "planning_data") == {"zone": "R-1"}) == (True, False)


def test_notes_on_one_step_leave_the_other_steps(two):
    from app.modules.permits.review.queries import set_step_notes

    add = "INSERT INTO permit_workflow_steps (permit_id, step_name, notes) VALUES (%s, 'Fire', 'As it was') RETURNING id"
    other, step = (sql(add, two[1]["id"])[0] for _ in range(2))
    with pool.connection() as conn:
        set_step_notes(conn, step, "Fire", "Changed")
    assert [sql("SELECT notes FROM permit_workflow_steps WHERE id = %s", i)[0] for i in (other, step)] == ["As it was", "Changed"]


def test_a_report_lists_only_inspections_still_to_come(two):
    from app.modules.permits.reports.queries import scheduled_inspections

    other, permit = two
    for listed, result in ((permit, "scheduled"), (permit, "passed"), (other, "scheduled")):
        inspection(listed, result)
    with pool.connection() as conn:
        assert [row["permit_id"] for row in scheduled_inspections(conn, [permit["id"]])] == [permit["id"]]


def test_a_renewal_finds_only_the_bills_it_names(admin_client):
    from app.modules.permits.renewals.queries import bills_with_references

    named, _ = make_bill(admin_client), make_bill(admin_client)
    with pool.connection() as conn:
        assert [row["reference_number"] for row in bills_with_references(conn, [named["reference_number"]])] == [named["reference_number"]]


@pytest.mark.parametrize(("result", "made"), [("scheduled", False), ("failed", True)])
def test_an_inspection_is_dated_as_done_only_once_somebody_was_there(admin_client, two, result, made):
    body = {"inspection_type": "Framing", "result": result, "notes": "Seen on site"}
    ok(agree(admin_client, "POST", f"/api/permits/{two[1]['id']}/inspections", json=body), 201)
    assert sql("SELECT completed_at IS NOT NULL FROM permit_inspections WHERE permit_id = %s", two[1]["id"])[0] is made


def test_the_least_surcharge_is_due_only_for_work_with_a_value_or_a_fee():
    from app.modules.permits.reports.doli_ledger import _Sorted, _surcharge

    cfg = {"surcharge_rate": 0.0005, "min_surcharge": 1.0}
    assert [_surcharge(cfg, _Sorted(), value, charged) for value, charged in ((0, 0), (1, 0), (0, 1))] == [0, 100, 100]


# ------------------------------------------------------------------ contractors


def test_each_contractor_and_document_is_found_by_its_own_number(admin_client):
    from app.modules.permits.contractors import queries

    contractors = [make_contractor(admin_client, business_name=f"Builder {n}") for n in range(2)]
    ids, numbers = [c["id"] for c in contractors], [c["license_number"] for c in contractors]
    files = [add_row("contractor_documents", contractor_id=contractor, filename=f"{n}.pdf", object_key=f"key-{n}", doc_category="License")
             for n, contractor in enumerate((*ids, ids[1]))]
    with pool.connection() as conn:
        for find in (queries.contractor, queries.license_of_contractor, queries.lock_contractor_to_delete):
            assert [find(conn, n)["license_number"] for n in ids] == numbers
        assert not queries.lock_contractor(conn, max(ids) + 1)
        assert [queries.lock_contractor_insurance(conn, n)["business_name"] for n in ids] == ["Builder 0", "Builder 1"]
        assert [queries.count_documents(conn, n) for n in ids] == [1, 2]
        assert [queries.lock_document_keys(conn, n) for n in ids] == [["key-0"], ["key-1", "key-2"]]
        for find in (queries.document_to_download, queries.document_to_check):
            assert [find(conn, ids[1], n)["filename"] for n in files[1:]] == ["1.pdf", "2.pdf"]
            assert find(conn, ids[0], files[1]) is None
        assert queries.toggle_superseded(conn, ids[0], files[1]) is None
        assert queries.toggle_superseded(conn, ids[1], files[1])["filename"] == "1.pdf"
    assert column("contractor_documents", "is_superseded") == [False, True, False]
    with pool.connection() as conn:
        assert queries.delete_document(conn, ids[0], files[1]) is None
        assert queries.delete_document(conn, ids[1], files[1])["filename"] == "1.pdf"
        queries.delete_documents_of_file(conn, ids[1], "key-0")
        assert queries.delete_contractor(conn, ids[1])["license_number"] == numbers[1]
    assert (column("contractor_licenses", "id"), column("contractor_documents", "id")) == (ids[:1], files[:1])


def test_an_account_is_offered_only_a_registration_that_no_account_has(admin_client):
    from app.modules.permits.contractors import queries
    from tests.support.accounts import make_user

    _, free = (make_contractor(admin_client, email="Pat@example.com", business_name=name) for name in ("Oakwood", "Elmwood"))
    with pool.connection() as conn:
        conn.execute("UPDATE contractor_licenses SET user_id = %s WHERE id <> %s", (make_user("applicant")["id"], free["id"]))
        for look in (queries.unclaimed_contractor, queries.lock_unclaimed_contractor):
            assert look(conn, "pat@example.com")["id"] == free["id"]
        found = queries.active_contractors(conn, "elmwood", limit=10, offset=0)
    assert [row["id"] for row in found] == [free["id"]]


def test_a_contractors_document_without_a_file_has_nothing_to_delete(admin_client):
    from app.modules.permits.contractors.queries import lock_document_keys

    contractor = make_contractor(admin_client)["id"]
    for key in ("", "key"):
        add_row("contractor_documents", contractor_id=contractor, filename="a.pdf", object_key=key, doc_category="License")
    with pool.connection() as conn:
        assert lock_document_keys(conn, contractor) == ["key"]
