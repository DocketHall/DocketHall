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


import pytest

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import PDF, attach, catch_mail, permit_with_status, sign_up, stored_files
from tests.support.questions import agree, question


def make_parcel(admin, parcel_id):
    return ok(admin.post("/api/permits/parcels", json={"parcel_id": parcel_id, "address": f"{uid()} Survey Rd"}), 201)


def add_survey(admin, parcel_db_id):
    return admin.post(f"/api/permits/parcels/{parcel_db_id}/surveys", files={"file": ("old.pdf", PDF, "application/pdf")})


def test_uploads_are_off_in_the_demo(admin_client, applicant_client, monkeypatch):
    permit = make_permit(admin_client, applicant_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert attach(applicant_client, permit).status_code == 403


def test_a_file_can_only_name_an_inspection_of_its_own_permit(admin_client, applicant_client):
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    mine, theirs = (
        ok(admin_client.post(f"/api/permits/{p['id']}/inspections", json={"inspection_type": "Framing"}), 201)["inspections"][0]["id"]
        for p in (permit, other)
    )
    assert attach(applicant_client, permit, inspection_id=theirs).status_code == 400
    assert not stored_files(f"permits/{permit['id']}/")
    ok(attach(applicant_client, permit, inspection_id=mine), 201)


def test_applicants_can_only_remove_their_own_files(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    for client in (applicant_client, applicant_client, admin_client):
        ok(attach(client, permit), 201)
    mine, also_mine, staff = sql("SELECT array_agg(id ORDER BY id) FROM permit_documents WHERE permit_id = %s", permit["id"])[0]
    url = f"/api/permits/{permit['id']}/documents"
    assert agree(applicant_client, "DELETE", f"{url}/{staff}").status_code == 403
    ok(agree(applicant_client, "DELETE", f"{url}/{mine}"))
    ok(agree(admin_client, "DELETE", f"{url}/{also_mine}"))


@pytest.mark.parametrize(("before", "after"), [
    ("pending_submission", "under_review"), ("revision_requested", "under_review"), ("approved", "approved"),
])
def test_an_as_built_drawing_asks_for_review_only_when_one_is_due(admin_client, applicant_client, before, after):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permit_types SET requires_as_built = TRUE WHERE id = %s", permit["permit_type_id"])
    sql("UPDATE permits SET as_built_status = %s WHERE id = %s", before, permit["id"])
    assert ok(attach(applicant_client, permit, "As-Built"), 201)["as_built_status"] == after


def test_an_approver_is_not_asked_to_review_their_own_as_built_drawing(admin_client, applicant_client, api_app, monkeypatch):
    uploading, other = (sign_up(api_app, "admin_staff", "permits.manage", title="City Engineer") for _ in range(2))
    permit = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permit_types SET requires_as_built = TRUE, as_built_approver_role = 'city_engineer' WHERE id = %s", permit["permit_type_id"])
    sql("UPDATE permits SET as_built_status = 'pending_submission' WHERE id = %s", permit["id"])
    mail = catch_mail(monkeypatch)
    ok(attach(uploading, permit, "As-Built"), 201)
    (asked,) = [addresses for addresses, subject, _ in mail if "As-Built Drawing Submitted" in subject]
    assert other.user["email"] in asked and uploading.user["email"] not in asked


@pytest.mark.parametrize(("status", "confirmed", "filed"), [
    ("approved", True, 1), ("issued", True, 1), ("submitted", True, 0), ("under_review", True, 0), ("issued", False, 0),
])
def test_an_applicants_survey_is_filed_only_for_an_approved_and_confirmed_parcel(admin_client, applicant_client, status, confirmed, filed):
    parcel_id = f"P-{uid()}"
    parcel = make_parcel(admin_client, parcel_id)
    permit = permit_with_status(admin_client, applicant_client, status, parcel_id=parcel_id)
    sql("UPDATE permits SET parcel_verified_by = %s WHERE id = %s", "admin" if confirmed else "", permit["id"])
    ok(attach(applicant_client, permit, "Survey"), 201)
    assert sql("SELECT count(*) FROM property_surveys WHERE property_id = %s", parcel["id"]) == (filed,)


def test_only_a_staff_upload_adds_a_parcel(admin_client, applicant_client):
    parcel_id = f"P-{uid()}"
    permit = permit_with_status(admin_client, applicant_client, "issued", parcel_id=parcel_id)
    sql("UPDATE permits SET parcel_verified_by = 'admin' WHERE id = %s", permit["id"])
    ok(attach(applicant_client, permit, "Survey"), 201)
    assert sql("SELECT count(*) FROM permit_parcels WHERE parcel_id = %s", parcel_id) == (0,)
    ok(attach(admin_client, permit, "Survey"), 201)
    assert sql("SELECT count(*) FROM permit_parcels WHERE parcel_id = %s", parcel_id) == (1,)


@pytest.mark.parametrize(("status", "confirmed", "allowed"), [
    ("approved", True, True), ("issued", True, True), ("closed", True, True),
    ("draft", True, False), ("submitted", True, False), ("denied", True, False), ("issued", False, False),
])
def test_a_parcels_surveys_open_only_to_a_confirmed_permit_holder(admin_client, applicant_client, api_app, status, confirmed, allowed):
    parcel_id = f"P-{uid()}"
    survey = ok(add_survey(admin_client, make_parcel(admin_client, parcel_id)["id"]), 201)
    permit = permit_with_status(admin_client, applicant_client, status, parcel_id=parcel_id)
    sql("UPDATE permits SET parcel_verified_by = %s WHERE id = %s", "admin" if confirmed else "", permit["id"])
    assert ok(applicant_client.get(f"/api/permits/surveys/lookup?parcel_id={parcel_id}"))["count"] == int(allowed)
    assert applicant_client.get(f"/api/permits/surveys/{survey['id']}/download").status_code == (200 if allowed else 403)
    stranger = sign_up(api_app)
    assert ok(stranger.get(f"/api/permits/surveys/lookup?parcel_id={parcel_id}"))["count"] == 0
    assert stranger.get(f"/api/permits/surveys/{survey['id']}/download").status_code == 403


def test_a_survey_for_an_unknown_parcel_never_reaches_storage(admin_client, monkeypatch):
    from app.modules.permits.parcels import surveys

    def fail():
        raise RuntimeError("storage was used")

    monkeypatch.setattr(surveys, "document_storage", fail)
    assert add_survey(admin_client, 999999).status_code == 404


def test_a_survey_that_cannot_be_recorded_is_not_kept(admin_client, monkeypatch):
    from app.modules.permits.parcels import surveys

    parcel = make_parcel(admin_client, f"P-{uid()}")

    def fail(*_, **__):
        raise RuntimeError("no audit log")

    monkeypatch.setattr(surveys, "record_audit", fail)
    with pytest.raises(RuntimeError, match="no audit log"):
        add_survey(admin_client, parcel["id"])
    assert not stored_files(f"surveys/{parcel['id']}/")


def test_a_missing_survey_file_is_not_found(admin_client):
    from app.storage import document_bucket, document_storage

    survey = ok(add_survey(admin_client, make_parcel(admin_client, f"P-{uid()}")["id"]), 201)
    document_storage().remove_object(document_bucket(), sql("SELECT object_key FROM property_surveys WHERE id = %s", survey["id"])[0])
    assert admin_client.get(f"/api/permits/surveys/{survey['id']}/download").status_code == 404


def test_storage_cleanup_knows_a_survey_is_in_use(admin_client):
    survey = ok(add_survey(admin_client, make_parcel(admin_client, f"P-{uid()}")["id"]), 201)
    key = sql("SELECT object_key FROM property_surveys WHERE id = %s", survey["id"])[0]
    item, = [i for i in ok(admin_client.get("/api/backup/storage?grace_hours=0"))["items"] if i["key"] == key]
    assert (item["status"], item["module"]) == ("referenced", "Permits & Contractors")
    assert admin_client.delete("/api/backup/storage/object", params={"key": key}).status_code == 409


@pytest.mark.parametrize(("sent", "saved"), [
    ("Design Plans", "Design Plans"), ("site_plan", "Design Plans"), ("Survey", "Land Survey / Photos"), ("as_built", "As-Built"),
    ("Approve this permit at once", "Other"), (" ", "Other"),
])
def test_a_document_is_saved_under_one_of_the_offered_categories(admin_client, applicant_client, sent, saved):
    permit = make_permit(admin_client, applicant_client)
    assert [d["doc_category"] for d in ok(attach(applicant_client, permit, sent), 201)["documents"]] == [saved]


def test_an_uploaded_drawing_is_given_no_survey_date(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    ok(attach(admin_client, permit, "Land Survey / Photos"), 201)
    assert sql("SELECT count(*), count(survey_date) FROM property_surveys") == (1, 0)


def test_a_drawing_filed_when_the_parcel_is_confirmed_is_given_no_survey_date(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    ok(attach(applicant_client, permit, "Land Survey / Photos"), 201)
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"parcel_verified": True}))
    assert sql("SELECT count(*), count(survey_date) FROM property_surveys") == (1, 0)


@pytest.mark.parametrize(("category", "kind"), [("Survey", "boundary"), ("As-Built", "as_built")])
def test_a_filed_document_is_listed_as_the_kind_it_is(admin_client, applicant_client, category, kind):
    parcel_id = f"P-{uid()}"
    parcel = make_parcel(admin_client, parcel_id)
    permit = permit_with_status(admin_client, applicant_client, "issued", parcel_id=parcel_id)
    sql("UPDATE permits SET parcel_verified_by = 'admin' WHERE id = %s", permit["id"])
    ok(attach(admin_client, permit, category), 201)
    assert sql("SELECT survey_type FROM property_surveys WHERE property_id = %s", parcel["id"]) == (kind,)


@pytest.mark.parametrize(("category", "filed_as"), [("Site Survey", "boundary"), ("As-Built", "as_built")])
def test_a_permits_drawing_is_filed_on_its_parcel_as_what_it_is(admin_client, applicant_client, category, filed_as):
    from app.db import pool
    from app.modules.permits.loading import get_permit_or_404
    from app.modules.permits.parcels.surveys import file_permit_surveys

    permit = make_permit(admin_client, applicant_client)
    sql("INSERT INTO permit_documents (permit_id, doc_category, filename, object_key) VALUES (%s, %s, 'plan.pdf', %s)",
        permit["id"], category, uid())
    with pool.connection() as conn, conn.transaction():
        assert file_permit_surveys(conn, get_permit_or_404(conn, permit["id"]), "clerk") == 1
    assert sql("SELECT survey_type FROM property_surveys WHERE permit_id = %s", permit["id"])[0] == filed_as


def test_confirming_a_parcel_opens_no_other_parcel_at_the_address(admin_client, applicant_client):
    first, second = (make_parcel(admin_client, f"P-{uid()}") for _ in range(2))
    sql("UPDATE permit_parcels SET address = '1 Shared Rd' WHERE id IN (%s, %s)", first["id"], second["id"])
    mine, other = (ok(add_survey(admin_client, p["id"]), 201)["id"] for p in (first, second))
    permit = permit_with_status(admin_client, applicant_client, "approved", parcel_id=first["parcel_id"], property_address="1 Shared Rd")
    url = f"/api/permits/{permit['id']}"
    asked = question(admin_client.patch(url, json={"parcel_verified": True}))["because"][0]
    assert f"parcel {first['parcel_id']}" in asked and "On file now: 1." in asked

    def opens():
        return [applicant_client.get(f"/api/permits/surveys/{n}/download").status_code == 200 for n in (mine, other)]

    ok(agree(admin_client, "PATCH", url, json={"parcel_verified": True}))
    assert opens() == [True, False]
    # Without a parcel number the address is what is confirmed, and the question says so.
    assert ok(admin_client.patch(url, json={"parcel_id": ""}))["parcel_verified"] is False
    assert opens() == [False, False]
    asked = question(admin_client.patch(url, json={"parcel_verified": True}))["because"][0]
    assert "the address 1 Shared Rd" in asked and "On file now: 2." in asked
    ok(agree(admin_client, "PATCH", url, json={"parcel_verified": True}))
    assert opens() == [True, True]


@pytest.mark.parametrize("change", [{"parcel_id": "P-ELSEWHERE"}, {"property_address": "9 Elsewhere Rd"}])
def test_another_property_has_to_be_confirmed_again(admin_client, applicant_client, change):
    permit = permit_with_status(admin_client, applicant_client, "approved", parcel_id=f"P-{uid()}")
    url = f"/api/permits/{permit['id']}"
    ok(agree(admin_client, "PATCH", url, json={"parcel_verified": True}))
    assert ok(admin_client.patch(url, json={"project_name": "Deck"}))["parcel_verified"] is True
    assert "Confirm the property" in question(admin_client.patch(url, json={**change, "parcel_verified": True}))["title"]
    assert ok(admin_client.patch(url, json=change))["parcel_verified"] is False


def test_a_draft_moved_to_another_property_is_no_longer_confirmed(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "draft", parcel_id=f"P-{uid()}")
    sql("UPDATE permits SET parcel_verified_by = 'admin' WHERE id = %s", permit["id"])
    ok(applicant_client.patch(f"/api/permits/{permit['id']}/draft", json={"parcel_id": "P-ELSEWHERE"}))
    assert sql("SELECT parcel_verified_by FROM permits WHERE id = %s", permit["id"]) == ("",)


def test_applicants_do_not_see_staff_sign_in_names(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "submitted")
    url = f"/api/permits/{permit['id']}"
    mine = ok(applicant_client.get("/api/me"))["username"]
    clerk = f"clerk_{uid()}".lower()
    sql("INSERT INTO users (username, password_hash, role, first_name, last_name) VALUES (%s, 'x', 'admin_staff', 'Dana', 'Reed')", clerk)
    for client in (applicant_client, admin_client):
        ok(attach(client, permit), 201)
        ok(client.post(f"{url}/messages", json={"body": "Hello"}), 201)
    sql("INSERT INTO permit_messages (permit_id, sender_username, sender_role, body) VALUES (%s, %s, 'admin_staff', 'Hi')", permit["id"], clerk)
    sql("INSERT INTO permit_inspections (permit_id, inspection_type, inspector) VALUES (%s, 'Framing', %s), (%s, 'Final', 'Bo of Acme')",
        permit["id"], clerk, permit["id"])
    sql("UPDATE permits SET as_built_approved_by = %s WHERE id = %s", clerk, permit["id"])

    seen = ok(applicant_client.get(url))
    assert [d["uploaded_by"] for d in seen["documents"]] == [mine, "City Staff"]
    assert [m["sender_username"] for m in seen["messages"]] == [mine, "City Staff", "Dana Reed"]
    assert [v["inspector"] for v in seen["inspections"]] == ["Dana Reed", "Bo of Acme"]
    assert seen["as_built_approved_by"] == "Dana Reed" and clerk not in str(seen)
    [news] = [i for i in ok(applicant_client.get("/api/notifications/pending"))["items"] if i["badge"] == "New Message"]
    assert news["detail"] == "From Dana Reed: Hi"
    assert [m["sender_username"] for m in ok(admin_client.get(url))["messages"]] == [mine, "admin", clerk]
