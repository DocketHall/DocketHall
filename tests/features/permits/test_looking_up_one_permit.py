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

"""A list or a look-up of permits, types or contractors gives what was asked for, and nothing else."""

import pytest

from app.db import pool
from tests.support.payments import make_permit, sql
from tests.support.permits import make_contractor
from tests.support.rows import add_row, column


@pytest.fixture()
def two(admin_client, applicant_client):
    return [make_permit(admin_client, applicant_client) for _ in range(2)]


def test_an_applicant_lists_only_their_own_permits(api_client):
    from app.modules.permits.queries import permits_of
    from tests.support.accounts import make_user

    people = [make_user("applicant")["id"] for _ in range(2)]
    permits = [add_row("permits", permit_number=f"P-{n}", applicant_user_id=person) for n, person in enumerate(people)]
    with pool.connection() as conn:
        assert [[row["id"] for row in permits_of(conn, person, limit=10, offset=0)] for person in people] == [[n] for n in permits]


def test_the_queue_holds_only_permits_with_a_step_or_work_still_open(api_client):
    from app.modules.permits.queries import permits_to_export

    def permit(number, step="", **fields):
        made = add_row("permits", permit_number=number, **fields)
        if step:
            add_row("permit_workflow_steps", permit_id=made, step_name="Review", status=step, assigned_to="kim")

    permit("open step", "in_progress", status="under_review")
    permit("step done", "approved", status="under_review")
    permit("no step", status="under_review")
    permit("closed", "in_progress", status="closed")
    permit("mine", status="under_review", assigned_to="kim")
    permit("mine, issued", status="issued", assigned_to="kim")
    with pool.connection() as conn:
        found = [{row["permit_number"] for row in permits_to_export(conn, queue, "", "kim", limit=10)} for queue in ("outstanding_review", "waiting_on_me")]
    assert found == [{"open step"}, {"open step", "mine"}]


def test_each_permit_is_looked_up_by_its_own_number(two):
    from app.modules.permits import queries

    numbers = [permit["permit_number"] for permit in two]
    for n, permit in enumerate(two):
        add_row("permit_documents", permit_id=permit["id"], filename="a.pdf", object_key=f"key-{n}")
    with pool.connection() as conn:
        assert [queries.lock_permit_to_delete(conn, permit["id"])["permit_number"] for permit in two] == numbers
        conn.execute("UPDATE permits SET applicant_user_id = NULL WHERE id = %s", (two[0]["id"],))
        assert [queries.applicant_of(conn, permit["id"])["applicant_user_id"] is None for permit in two] == [True, False]
        assert [queries.file_keys(conn, permit["id"]) for permit in two] == [["key-0"], ["key-1"]]


def test_one_link_of_a_permit_is_found_and_deleted(two):
    from app.modules.permits.queries import delete_link, link_of_permit

    first, second = (permit["id"] for permit in two)
    links = [add_row("permit_links", source_permit_id=source, target_permit_id=target, link_type="related") for source, target in ((first, second), (second, first))]
    with pool.connection() as conn:
        assert [link_of_permit(conn, second, link)["source_permit_id"] for link in links] == [first, second]
        delete_link(conn, links[1])
    assert column("permit_links", "id") == links[:1]


def test_as_built_drawings_are_decided_on_for_one_permit(two):
    from app.modules.permits.queries import approve_as_built, ask_for_new_as_built

    def as_built():
        return [sql("SELECT as_built_status FROM permits WHERE id = %s", permit["id"])[0] for permit in two]

    before = as_built()[0]
    for decide, status in ((lambda conn: approve_as_built(conn, two[1]["id"], "kim"), "approved"),
                           (lambda conn: ask_for_new_as_built(conn, two[1]["id"]), "revision_requested")):
        with pool.connection() as conn:
            decide(conn)
        assert as_built() == [before, status]


def test_a_parcel_or_contractor_is_found_by_what_was_typed(admin_client):
    from app.modules.permits.queries import contractors_in_order, parcel_exists

    add_row("permit_parcels", parcel_id="AB-1")
    _, second = (make_contractor(admin_client, business_name=name) for name in ("Oakwood", "Elmwood"))
    with pool.connection() as conn:
        assert [parcel_exists(conn, number) for number in ("ab-1", "ab-2")] == [True, False]
        assert [row["id"] for row in contractors_in_order(conn, "elmwood", "", limit=10, offset=0)] == [second["id"]]


# ------------------------------------------------------------------ applying


def test_a_type_or_an_item_is_found_by_its_own_number_while_it_is_offered(api_client):
    from app.modules.permits.applications import queries

    types = [add_row("permit_types", name=f"Test type {n}", is_active=n < 2) for n in range(3)]
    uses = [add_row("permit_uses", permit_type_id=types[0], name=f"Use {n}", fee_amount_cents=n, is_active=n < 2) for n in range(3)]
    names, retired = ["Test type 0", "Test type 1"], types[2]
    with pool.connection() as conn:
        assert [queries.active_type(conn, n)["name"] for n in types[:2]] == names and not queries.active_type(conn, retired)
        assert [queries.type_to_edit(conn, n, or_retired=False)["name"] for n in types[:2]] == names
        assert [bool(queries.type_to_edit(conn, retired, or_retired=also)) for also in (False, True)] == [False, True]
        assert [queries.type_to_resubmit(conn, n)["name"] for n in types] == [*names, "Test type 2"]
        assert [queries.use_to_resubmit(conn, n)["fee_amount_cents"] for n in uses] == [0, 1, 2]
        assert [queries.active_use(conn, n, types[0])["name"] for n in uses[:2]] == ["Use 0", "Use 1"]
        assert not queries.active_use(conn, uses[2], types[0]) and not queries.active_use(conn, uses[0], types[1])
        assert [queries.use_to_edit(conn, n, types[0], or_retired=False)["name"] for n in uses[:2]] == ["Use 0", "Use 1"]
        assert [bool(queries.use_to_edit(conn, uses[2], types[0], or_retired=also)) for also in (False, True)] == [False, True]
        assert not queries.use_to_edit(conn, uses[0], types[1], or_retired=True)


def test_an_applicants_permits_are_counted_apart_from_the_others(api_client):
    from app.modules.permits.applications import queries
    from tests.support.accounts import make_user

    people = [make_user("applicant")["id"] for _ in range(2)]
    permits = [add_row("permits", permit_number=f"P-{n}", applicant_user_id=person, status=status, project_name=f"Project {n}")
               for n, (person, status) in enumerate(((people[0], "draft"), (people[1], "draft"), (people[1], "submitted"), (people[1], "closed")))]
    with pool.connection() as conn:
        assert [queries.count_drafts(conn, person) for person in people] == [1, 1]
        assert [queries.count_active(conn, person) for person in people] == [1, 2]
        assert [queries.owner_and_project(conn, n)["project_name"] for n in permits] == [f"Project {n}" for n in range(4)]


def test_an_application_changes_only_its_own_permit(api_client):
    from app.modules.permits.applications import queries

    permits = [add_row("permits", permit_number=f"P-{n}", fee_amount_cents=1, parcel_verified_by="kim") for n in range(4)]
    _, changed, paid, billed = permits
    add_row("permit_fee_entries", permit_id=billed, entry_type="fee", category="base_permit", description="Fee", amount_cents=1)
    with pool.connection() as conn:
        conn.execute("UPDATE permits SET payment_status = 'paid' WHERE id = %s", (paid,))
        queries.give_number(conn, changed)
        queries.set_escrow_required(conn, changed, 5)
        queries.forget_parcel_check(conn, changed)
        for permit in (changed, paid, billed):
            queries.set_quoted_fee(conn, permit, 9)
    assert [number.startswith("PRM-") for number in column("permits", "permit_number")] == [False, True, False, False]
    assert column("permits", "escrow_required_cents") == [0, 5, 0, 0]
    assert column("permits", "parcel_verified_by") == ["kim", "", "kim", "kim"]
    assert column("permits", "fee_amount_cents") == [1, 9, 1, 1]


def test_an_edited_application_is_written_to_its_own_permit(two):
    from app.modules.permits.applications.queries import update_draft

    kept = dict.fromkeys(("permit_type_id", "permit_use_id", "fee_amount_cents", "contractor_id", "applicant_name", "applicant_email",
                          "applicant_email_set_by", "applicant_phone", "property_address", "building_name", "suite_name", "parcel_id", "owner_name",
                          "project_description", "estimated_value_cents", "accepted_terms"))
    with pool.connection() as conn:
        update_draft(conn, two[1]["id"], {**kept, "permit_type_name": "Fence", "permit_use_name": "", "permit_kind": "construction", "contractor_name": "",
                                          "contractor_license": "", "performed_by": "", "project_name": "Edited", "custom_data": "{}", "email_changed": False, "value_sent": False})
    assert [name == "Edited" for name in column("permits", "project_name")] == [False, True]


def test_only_what_the_applicant_did_since_the_last_request_is_an_answer(api_client):
    from app.modules.permits.applications.queries import answered_since_sent_back

    def log(permit, action, who="pat"):
        add_row("permit_activity_log", permit_id=permit, action=action, actor_username=who)

    answered, waiting, by_staff, viewed = permits = [add_row("permits", permit_number=f"P-{n}") for n in range(4)]
    log(waiting, "Message Sent")
    for permit in permits:
        log(permit, "Revisions Required", "kim")
    log(answered, "Message Sent")
    log(by_staff, "Message Sent", "kim")
    log(viewed, "Viewed")
    log(waiting, "Assigned", "kim")
    with pool.connection() as conn:
        assert [answered_since_sent_back(conn, permit, "pat") for permit in permits] == [True, False, False, False]


def test_steps_and_prerequisites_are_those_of_one_permit(two):
    from app.modules.permits.applications import queries

    first, second = (permit["id"] for permit in two)
    sql("DELETE FROM permit_workflow_steps")
    for permit, who, status in ((first, "kim", "in_progress"), (second, "lou", "in_progress"), (second, "", "in_progress"), (second, "ann", "approved")):
        add_row("permit_workflow_steps", permit_id=permit, step_name="Review", assigned_to=who, status=status)
    links = [add_row("permit_links", source_permit_id=source, target_permit_id=target, link_type=kind)
             for source, target, kind in ((second, first, "related"), (first, second, "enables"))]
    with pool.connection() as conn:
        assert [[row["assigned_to"] for row in queries.assigned_steps_in_progress(conn, permit)] for permit in (first, second)] == [["kim"], ["lou"]]
        assert queries.first_prerequisite(conn, first) is None
        assert queries.first_prerequisite(conn, second)["source_permit_id"] == first
        queries.delete_link(conn, links[1])
    assert column("permit_links", "id") == links[:1]
