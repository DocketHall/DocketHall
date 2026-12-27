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

"""What is done to one permit, contractor or parcel leaves the others alone, and each reader sees only their own."""

import pytest

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import PDF, attach, catch_mail, make_contractor, permit_with_status, set_status, sign_up
from tests.support.questions import agree


def call(function, *args):
    from app.db import pool

    with pool.connection() as conn:
        return function(conn, *args)


def two_permits(admin, applicant):
    return make_permit(admin, applicant), make_permit(admin, applicant)


def documents_of(permit):
    return sql("SELECT coalesce(array_agg(id ORDER BY id), '{}') FROM permit_documents WHERE permit_id = %s", permit["id"])[0]


def test_an_applicant_removes_a_file_only_while_their_own_permit_is_open(admin_client, applicant_client):
    approved, waiting = two_permits(admin_client, applicant_client)
    for permit in (approved, waiting):
        ok(attach(applicant_client, permit), 201)
    set_status(approved, "approved")
    assert agree(applicant_client, "DELETE", f"/api/permits/{approved['id']}/documents/{documents_of(approved)[0]}").status_code == 400
    assert agree(applicant_client, "DELETE", f"/api/permits/{waiting['id']}/documents/999999").status_code == 404
    ok(agree(applicant_client, "DELETE", f"/api/permits/{waiting['id']}/documents/{documents_of(waiting)[0]}"))


def test_staff_remove_a_file_only_through_its_own_permit(admin_client, applicant_client):
    mine, other = two_permits(admin_client, applicant_client)
    ok(attach(admin_client, mine), 201)
    number = documents_of(mine)[0]
    assert agree(admin_client, "DELETE", f"/api/permits/{other['id']}/documents/{number}").status_code == 404
    assert documents_of(mine) == [number]


def test_each_permit_has_its_own_room_for_files(admin_client, applicant_client, monkeypatch):
    monkeypatch.setattr("app.modules.permits.documents.MAX_DOCS_PER_PERMIT", 1)
    full, empty = two_permits(admin_client, applicant_client)
    ok(attach(applicant_client, full), 201)
    ok(attach(applicant_client, empty), 201)


def test_an_as_built_drawing_moves_only_its_own_permit_to_review(admin_client, applicant_client):
    mine = permit_with_status(admin_client, applicant_client, "issued")
    other = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permit_types SET requires_as_built = TRUE")
    sql("UPDATE permits SET as_built_status = 'pending_submission'")
    ok(attach(applicant_client, mine, "As-Built"), 201)
    assert sql("SELECT as_built_status FROM permits WHERE id = %s", other["id"])[0] == "pending_submission"


def test_a_checklist_entry_must_be_listed_for_the_permits_own_use(admin_client):
    from fastapi import HTTPException

    from app.modules.permits.documents import _checklist_name

    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": f"Type {uid()}"}), 201)["id"]
    first, second = (
        ok(admin_client.post("/api/permits/admin/uses", json={
            "permit_type_id": kind, "name": f"Use {uid()}", "extra_documents": [{"name": name}],
        }), 201)["id"]
        for name in ("Drainage Plan", "Site Photo")
    )
    assert call(_checklist_name, second, "site photo") == "Site Photo"
    with pytest.raises(HTTPException):
        call(_checklist_name, first, "site photo")


def test_an_applicant_is_offered_only_their_own_permits_to_link(admin_client, applicant_client, api_app):
    mine = make_permit(admin_client, applicant_client)
    make_permit(admin_client, sign_up(api_app))
    for params in ({}, {"q": "Pay St"}):
        found = ok(applicant_client.get("/api/permits/link-candidates", params=params))
        assert [p["id"] for p in found] == [mine["id"]]


def test_a_permit_cannot_be_linked_to_itself(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    res = admin_client.post(f"/api/permits/{permit['id']}/links", json={"related_permit_id": permit["id"]})
    assert (res.status_code, res.json()["detail"]) == (400, "Cannot link a permit to itself")


def test_an_applicant_reads_what_staff_send_but_not_their_notes(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}"
    ok(admin_client.post(f"{url}/messages", json={"body": "Please call"}), 201)
    ok(admin_client.post(f"{url}/messages", json={"body": "Check the lot line", "is_internal": True}), 201)

    def read(client):
        return [m["body"] for m in ok(client.get(url))["messages"]]

    assert read(applicant_client) == ["Please call"]
    assert read(admin_client) == ["Please call", "Check the lot line"]


def test_an_applicant_is_emailed_only_about_what_staff_send_them(admin_client, api_app, monkeypatch):
    person = sign_up(api_app)
    permit = make_permit(admin_client, person)
    entered = make_permit(admin_client, admin_client)  # by staff, for someone else
    sql("UPDATE permits SET applicant_email = 'alex@example.com'")
    sent = catch_mail(monkeypatch)

    def emailed(client, about, **message):
        sent.clear()
        ok(client.post(f"/api/permits/{about['id']}/messages", json={"body": "Hello", **message}), 201)
        return [to for to, subject, _ in sent if subject.startswith("[DocketHall] New Message on Permit")]

    assert len(emailed(admin_client, permit)) == 1
    assert emailed(admin_client, permit, is_internal=True) == []
    assert emailed(person, permit) == []
    assert len(emailed(admin_client, entered)) == 1


def test_only_working_staff_watch_a_permit(admin_client, applicant_client, api_app):
    from app.modules.permits.related_records import watchers_by_permit

    permit = make_permit(admin_client, applicant_client)
    here, gone = sign_up(api_app, "non_admin_staff"), sign_up(api_app, "non_admin_staff")
    for person in (here, gone):
        sql("INSERT INTO permit_watchers (permit_id, user_id) VALUES (%s, %s)", permit["id"], person.user["id"])
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", gone.user["id"])
    watching = call(watchers_by_permit, [permit["id"]])[permit["id"]]
    assert [w["username"] for w in watching] == [here.user["username"]]


def test_choosing_who_watches_a_permit_leaves_the_others_as_they_are(admin_client, applicant_client):
    mine, other = two_permits(admin_client, applicant_client)
    me = {"user_ids": [sql("SELECT id FROM users WHERE username = 'admin'")[0]]}
    for permit in (mine, other):
        ok(admin_client.put(f"/api/permits/{permit['id']}/watchers", json=me))
    ok(admin_client.put(f"/api/permits/{mine['id']}/watchers", json={"user_ids": []}))
    left = [ok(admin_client.get(f"/api/permits/{permit['id']}"))["watchers"] for permit in (mine, other)]
    assert [len(watchers) for watchers in left] == [0, 1]


def test_only_a_closed_permit_has_a_closing_date(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}"
    for status in ("under_review", "issued", "closed"):
        ok(agree(admin_client, "PATCH", url, json={"status": status}, reason="Agreed at the counter"))
        assert bool(ok(admin_client.get(url))["closed_at"]) == (status == "closed")


def test_reviewers_are_named_on_a_step_in_progress(admin_client, applicant_client):
    from app.modules.permits import application_queries as queries

    permit = make_permit(admin_client, applicant_client)
    sql("DELETE FROM permit_workflow_steps")
    for name, who, status in (("Now", "pat", "in_progress"), ("Later", "sam", "pending"), ("Anyone", "", "in_progress")):
        sql("INSERT INTO permit_workflow_steps (permit_id, step_name, assigned_to, status) VALUES (%s, %s, %s, %s)",
            permit["id"], name, who, status)
    assert [s["step_name"] for s in call(queries.assigned_steps_in_progress, permit["id"])] == ["Now"]


def test_a_quoted_fee_does_not_replace_what_the_ledger_already_charges(admin_client, applicant_client):
    from app.modules.permits import application_queries as queries

    permit = make_permit(admin_client, applicant_client)
    call(queries.insert_unpaid_fee, permit["id"], "base_permit", "Fee", 10000, "admin")
    before = sql("SELECT fee_amount FROM permits WHERE id = %s", permit["id"])[0]
    call(queries.set_quoted_fee, permit["id"], "$5.00")
    assert sql("SELECT fee_amount FROM permits WHERE id = %s", permit["id"])[0] == before


def contractor_file(contractor, name):
    return sql("INSERT INTO contractor_documents (contractor_id, doc_category, title, filename, object_key) "
               "VALUES (%s, 'Other', %s, %s, %s) RETURNING id", contractor, name, name, f"none/{name}")[0]


def test_removing_one_contractor_file_keeps_the_others(admin_client):
    contractor = make_contractor(admin_client)["id"]
    contractor_file(contractor, "bond.pdf")
    second = contractor_file(contractor, "license.pdf")
    ok(agree(admin_client, "DELETE", f"/api/permits/contractors/{contractor}/documents/{second}"))
    assert sql("SELECT array_agg(filename) FROM contractor_documents")[0] == ["bond.pdf"]


def test_a_new_insurance_certificate_replaces_only_that_contractors(admin_client):
    first, second = (make_contractor(admin_client)["id"] for _ in range(2))
    for contractor in (first, second):
        ok(admin_client.post(f"/api/permits/contractors/{contractor}/coi", files={"file": ("coi.pdf", PDF, "application/pdf")}), 201)
    assert sql("SELECT count(*) FROM contractor_documents WHERE NOT is_superseded")[0] == 2


def test_an_empty_insurance_certificate_is_refused(admin_client):
    contractor = make_contractor(admin_client)["id"]
    res = admin_client.post(f"/api/permits/contractors/{contractor}/coi", files={"file": ("coi.pdf", b"", "application/pdf")})
    assert (res.status_code, res.json()["detail"]) == (400, "Empty file")


def test_a_contractor_registers_a_license_number_that_is_not_taken(admin_client, applicant_client):
    make_contractor(admin_client)
    own = {"license_number": f"NEW-{uid()}", "business_name": "Elm Electric"}
    ok(applicant_client.post("/api/permits/contractors/mine", json=own), 201)


@pytest.mark.parametrize(("field", "stored", "changed"), [
    ("license_expires_at", "2030-01-31", "2031-01-31"),
    ("insurance_carrier", "Acme Mutual", "Elm Mutual"),
    ("insurance_policy_no", "P-1", "P-2"),
    ("bond_expires_at", "2030-02-28", "2031-02-28"),
])
def test_only_a_changed_license_or_insurance_detail_needs_approval_again(admin_client, applicant_client, field, stored, changed):
    contractor = make_contractor(admin_client)["id"]
    user_id = ok(applicant_client.get("/api/me"))["id"]
    sql(f"UPDATE contractor_licenses SET status = 'active', user_id = %s, {field} = %s WHERE id = %s", user_id, stored, contractor)

    def save(value):
        answer = ok(agree(applicant_client, "PATCH", "/api/permits/contractors/mine", json={field: value}))["contractor"]
        return answer["status"], answer[field]

    assert save(stored) == ("active", stored)
    assert save(changed) == ("pending", changed)


def make_parcel(admin, parcel_id, address):
    return ok(admin.post("/api/permits/parcels", json={"parcel_id": parcel_id, "address": address}), 201)["id"]


def test_a_permit_finds_its_parcel_by_number_or_address_alone(admin_client):
    from app.modules.permits.surveys import find_or_create_parcel_for_permit as find

    make_parcel(admin_client, "A-1", "1 First Rd")
    second = make_parcel(admin_client, "B-2", "2 Second Rd")
    assert call(find, {"property_address": "2 SECOND RD"}) == second
    assert call(find, {"parcel_id": "b-2"}) == second
    profile = ok(admin_client.get("/api/permits/parcels/profile", params={"parcel_id": "b-2"}))
    assert profile["parcel"]["parcel_id"] == "B-2"
    # The ID made for a permit without one is taken by a parcel at another address.
    made = make_parcel(admin_client, "addr-7", "7 Third Rd")
    assert call(lambda conn: find(conn, {"id": 7, "property_address": "8 Fourth Rd"}, allow_create=True)) == made
    assert call(find, {}) is None


def test_only_the_permits_own_survey_files_go_on_its_parcel(admin_client, applicant_client):
    from app.modules.permits.surveys import file_permit_surveys

    surveyed, plain = two_permits(admin_client, applicant_client)
    sql("INSERT INTO permit_documents (permit_id, doc_category, filename, object_key) VALUES (%s, 'Survey', 'lot.pdf', 'none/lot')",
        surveyed["id"])
    assert call(file_permit_surveys, plain, "admin") == 0
    assert call(file_permit_surveys, surveyed, "admin") == 1


def test_an_empty_historical_survey_is_refused(admin_client):
    parcel = make_parcel(admin_client, "A-1", "1 First Rd")
    res = admin_client.post(f"/api/permits/parcels/{parcel}/surveys", files={"file": ("old.pdf", b"", "application/pdf")})
    assert (res.status_code, res.json()["detail"]) == (400, "File is empty or exceeds max size")


def test_a_property_is_asked_for_by_number_or_address(admin_client):
    assert admin_client.get("/api/permits/parcels/profile", params={"parcel_id": " "}).status_code == 400


def test_compliance_programs_show_only_while_they_are_on(admin_client, monkeypatch):
    sql("INSERT INTO recurring_compliance_programs (property_address, parcel_id) VALUES ('1 First Rd', 'A-1')")

    def programs():
        return ok(admin_client.get("/api/permits/parcels/profile", params={"parcel_id": "A-1"}))["compliance_programs"]

    assert len(programs()) == 1
    monkeypatch.setattr("app.modules.permits.parcel_views.is_feature_enabled", lambda *_: False)
    assert programs() == []
