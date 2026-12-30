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


"""What a case shows to residents, and to staff who may not open confidential files."""

import json

import pytest
from tests.support.accounts import make_user, sign_in
from tests.support.assistant import run, staff
from tests.support import complaints
from tests.support.complaints import attach, file_complaint
from tests.support.payments import ok, sql, turn_off
from tests.support.permits import sign_up
from tests.support.questions import agree

URL = "/api/complaints"


@pytest.fixture()
def case(admin_client, api_app):
    """A resident and the complaint they filed, with a reply from staff."""
    resident = sign_up(api_app)
    made = ok(resident.post(f"{URL}/public", json={
        "conduct_description": "Tall grass", "subject_property_address": "2 Elm St", "person_involved": "Sam Neighbor"}))
    ok(admin_client.post(f"{URL}/{made['id']}/messages", json={"body": "We will look"}), 201)
    return resident, made


def test_a_new_complaint_stays_out_of_the_public_log_until_staff_act(admin_client, anon_client, case):
    _, made = case

    def listed():
        shown = [i["id"] for i in ok(anon_client.get(f"{URL}/public-log"))["items"]]
        asked = [i["id"] for i in ok(anon_client.get(f"{URL}/public-log?status=submitted"))["items"]]
        assert asked == []
        return shown

    assert listed() == []
    ok(admin_client.patch(f"{URL}/{made['id']}", json={"status": "investigating"}))
    assert listed() == [made["id"]]


def test_the_account_page_lists_the_residents_own_complaints_while_the_feature_is_on(anon_client, case):
    resident, made = case
    file_complaint(anon_client)

    def listed():
        return [c["id"] for c in ok(resident.get("/api/my-account/summary"))["complaints"]]

    assert listed() == [made["id"]]
    turn_off("complaints")
    assert listed() == []


def test_residents_do_not_see_staff_sign_in_names(case):
    resident, made = case
    posted = ok(resident.post(f"{URL}/{made['id']}/messages", json={"body": "Thank you"}), 201)["messages"]
    listed = ok(resident.get(f"{URL}/mine"))["items"][0]["messages"]
    for messages in (posted, listed):
        assert {m["body"]: m["sender_username"] for m in messages} == {
            "We will look": "City Staff", "Thank you": resident.user["username"]}


def test_a_reply_does_not_name_confidential_files(admin_client, case):
    _, made = case
    ok(admin_client.post(f"{URL}/{made['id']}/documents", files={"file": ("witness.txt", b"hello", "text/plain")},
                         data={"is_confidential": "true", "title": "Witness Jane"}))
    officer = sign_in(make_user("admin_staff")["username"])
    res = officer.post(f"{URL}/{made['id']}/messages", json={"body": "Noted"})
    assert res.status_code == 201 and res.json()["restricted_document_count"] == 1
    assert "witness.txt" not in res.text and "Witness Jane" not in res.text


def test_the_assistant_tells_only_case_staff_who_is_assigned(case):
    resident, made = case
    sql("UPDATE complaints SET assigned_to = 'inspector_bob' WHERE id = %s", made["id"])
    owner = {**staff("complaints.log"), "id": resident.user["id"], "username": resident.user["username"]}
    for user, named in ((owner, False), (staff("complaints.manage"), True)):
        answer = run("get_complaint_details", user, complaint_number=made["complaint_number"])
        assert answer["ok"] and ("inspector_bob" in json.dumps(answer, default=str)) == named


def test_the_assistant_finds_only_what_a_person_may_see(admin_client, anon_client, api_app, case):
    from app.modules.complaints import listings
    from app.db import pool

    resident, made = case
    other = file_complaint(anon_client, complainant_name="Pat Payer", subject_property_address="9 Oak Ave")
    ok(attach(admin_client, made, b"witness", "witness.txt", is_confidential="true"))
    ok(attach(resident, made, b"mine", "mine.txt"))
    owner = {**staff("complaints.log"), "id": resident.user["id"]}
    manager, trusted = staff("complaints.manage"), staff("complaints.manage", "complaints.view_private")
    with pool.connection() as conn:
        def found(user, text="", status=""):
            return [r["id"] for r in listings.cases_open_to(conn, user, text, status, 12)]

        assert found(owner) == [made["id"]]
        assert found(manager) == [other["id"], made["id"]]
        assert found(manager, "oak", " Submitted ") == [other["id"]]
        assert found(trusted, "Pat Payer") == []

        def shown(user, complaint):
            return listings.case_open_to(conn, user, f" {complaint['complaint_number'].lower()} ")

        assert shown(owner, other) is None
        assert [d["filename"] for d in shown(owner, made)["documents"]] == ["mine.txt"]
        assert [d["filename"] for d in shown(trusted, made)["documents"]] == ["witness.txt", "mine.txt"]
        assert shown(manager, made)["documents"] == []
        assert (shown(manager, other)["complainant_name"], shown(trusted, other)["complainant_name"]) == ("", "Pat Payer")


def test_whoever_added_a_file_may_see_release_and_delete_it(admin_client, api_app, case):
    """What staff add is confidential at first. The other files stay hidden from someone who may not see who complained."""
    resident, made = case
    url = f"{URL}/{made['id']}"
    ok(attach(resident, made, b"mine", "mine.txt"))
    clerk, colleague = (complaints.staff(api_app, "complaints.manage", "complaints.delete") for _ in range(2))
    shown = ok(attach(clerk, made, b"photo", "photo.txt"))
    assert ([d["filename"] for d in shown["documents"]], shown["restricted_document_count"]) == (["photo.txt"], 1)
    assert shown["documents"][0]["is_confidential"] is True
    photo = shown["documents"][0]["id"]
    seen = ok(colleague.get(url))
    assert (seen["documents"], seen["restricted_document_count"]) == ([], 2)
    assert (len(ok(admin_client.get(url))["documents"]), ok(admin_client.get(url))["restricted_document_count"]) == (2, 0)
    ok(admin_client.post(f"{url}/messages", json={"body": "Drive by first", "is_internal": True}), 201)
    assert "Drive by first" not in str(ok(attach(resident, made, b"more", "more.txt")))
    listed = next(c for c in ok(clerk.get(f"{URL}?limit=50"))["items"] if c["id"] == made["id"])
    assert [d["filename"] for d in listed["documents"]] == ["photo.txt"]

    assert clerk.get(f"{URL}/documents/{photo}/download").content == b"photo"
    assert colleague.get(f"{URL}/documents/{photo}/download").status_code == 403
    release = {"json": {"is_confidential": False}}
    assert colleague.patch(f"{url}/documents/{photo}", **release).status_code == 403
    ok(agree(clerk, "PATCH", f"{url}/documents/{photo}", **release))
    ok(clerk.patch(f"{url}/documents/{photo}", json={"is_confidential": True}))
    assert colleague.delete(f"{url}/documents/{photo}").status_code == 403
    assert clerk.delete(url).status_code == 403  # the resident's file still waits for review
    ok(agree(clerk, "DELETE", f"{url}/documents/{photo}"))
    assert ok(clerk.get(url))["documents"] == []


def test_staff_may_delete_a_complaint_whose_only_confidential_files_are_their_own(api_app, anon_client):
    clerk, colleague = (complaints.staff(api_app, "complaints.manage", "complaints.delete") for _ in range(2))
    made = file_complaint(anon_client)
    ok(attach(colleague, file_complaint(anon_client)))  # nothing to do with this one
    ok(attach(clerk, made))
    assert colleague.delete(f"{URL}/{made['id']}").status_code == 403
    ok(agree(clerk, "DELETE", f"{URL}/{made['id']}"))


@pytest.mark.parametrize("name", ["public", "resident", "anonymous"])
def test_an_account_named_like_a_stand_in_added_no_file(admin_client, api_app, anon_client, name):
    """Such an account can be older than the rule that refuses the name."""
    made = file_complaint(anon_client)
    file = ok(attach(admin_client, made, b"who complained", "letter.txt"))["documents"][0]["id"]
    sql("UPDATE complaint_documents SET uploaded_by = %s, pending_review = TRUE", name)
    clerk = complaints.staff(api_app, "complaints.manage", "complaints.delete")
    resident = sign_up(api_app)
    number, url = made["complaint_number"], f"{URL}/{made['id']}"
    for client in (clerk, resident):
        sql("DELETE FROM users WHERE username = %s", name)
        me = ok(client.get("/api/me"))["username"]
        sql("UPDATE users SET username = %s WHERE username = %s", name, me)
        assert ok(client.get("/api/me"))["username"] == name
        for waits in (True, False):
            sql("UPDATE complaint_documents SET pending_review = %s", waits)
            opened = client.get(f"{URL}/documents/{file}/download?complaint_number={number}")
            assert opened.status_code in (403, 404)
        if client is clerk:
            seen = ok(clerk.get(url))
            listed = next(c for c in ok(clerk.get(f"{URL}?limit=50"))["items"] if c["id"] == made["id"])
            assert [(c["documents"], c["restricted_document_count"]) for c in (seen, listed)] == [([], 1)] * 2
            assert clerk.patch(f"{url}/documents/{file}", json={"is_confidential": False}).status_code == 403
            assert clerk.delete(f"{url}/documents/{file}").status_code == 403
            assert clerk.delete(url).status_code == 403


def test_a_resident_with_the_name_of_a_former_clerk_sees_none_of_their_files(admin_client, api_app, anon_client):
    made = file_complaint(anon_client)
    file = ok(attach(admin_client, made, b"who complained", "letter.txt"))["documents"][0]["id"]
    resident = sign_up(api_app)
    sql("UPDATE complaint_documents SET uploaded_by = %s", ok(resident.get("/api/me"))["username"])
    ok(admin_client.patch(f"{URL}/{made['id']}", json={"status": "investigating"}))
    assert resident.get(f"{URL}/documents/{file}/download?complaint_number={made['complaint_number']}").status_code == 403


def test_who_filed_is_hidden_when_the_history_names_them_and_a_stand_in_is_not(api_app, anon_client):
    """An older case can name a filer in its history whose account is not linked to it."""
    made = file_complaint(anon_client)
    clerk = complaints.staff(api_app, "complaints.manage")

    def filed_by():
        return next(a["actor_username"] for a in ok(clerk.get(f"{URL}/{made['id']}"))["activity"] if a["action"] == "submitted")

    assert filed_by() == "public"
    sql("UPDATE complaint_activity_log SET actor_username = 'formerneighbor' WHERE action = 'submitted'")
    assert filed_by() == "Resident"


def test_the_public_is_not_sent_what_no_public_screen_shows(admin_client, anon_client, case):
    _, made = case
    url = f"{URL}/{made['id']}"
    ok(admin_client.patch(url, json={"status": "investigating", "citation_amount": "150", "reinspection_date": "2099-01-05"}))
    hidden = {"citation_amount", "citation_issued_at", "reinspection_date", "hearing_requested_at", "council_meeting_date"}
    (listed,) = ok(anon_client.get(f"{URL}/public-log"))["items"]
    found = ok(anon_client.get(f"{URL}/public-lookup", params={"number": made["complaint_number"]}))
    assert not hidden & listed.keys() and not hidden & found.keys()
    kept = ok(admin_client.get(url))
    assert (kept["citation_amount"], kept["reinspection_date"]) == ("$150.00", "2099-01-05")
