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


"""What contractors may do to their own registration."""

import pytest

from tests.support.payments import ok, sql, uid
from tests.support.permits import PDF, catch_mail, during, limit_rates, make_contractor, stored_files

MINE = "/api/permits/contractors/mine"


@pytest.fixture
def contractor(admin_client, applicant_client):
    mine = ok(applicant_client.post(MINE, json={"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders"}), 201)["contractor"]
    ok(admin_client.patch(f"/api/permits/contractors/{mine['id']}", json={"status": "active"}))
    return mine


def rename(client):
    return client.patch(MINE, json={"business_name": f"Builders {uid()}"})


def send_coi(client):
    return client.post(f"{MINE}/coi", files={"file": ("coi.pdf", PDF, "application/pdf")})


changes = pytest.mark.parametrize("change", [rename, send_coi])


def status_of(contractor):
    return sql("SELECT status FROM contractor_licenses WHERE id = %s", contractor["id"])[0]


@changes
def test_changes_wait_for_review(applicant_client, contractor, change):
    assert status_of(contractor) == "active"
    assert change(applicant_client).status_code in (200, 201)
    assert status_of(contractor) == "pending"


@changes
@pytest.mark.parametrize("status", ["suspended", "revoked"])
@pytest.mark.parametrize("meanwhile", [False, True])
def test_a_stopped_contractor_cannot_change_anything(applicant_client, contractor, change, status, meanwhile):
    query, params = "UPDATE contractor_licenses SET status = %s WHERE id = %s", (status, contractor["id"])
    if meanwhile:
        res, = during(query, params, lambda: change(applicant_client))
    else:
        sql(query, *params)
        res = change(applicant_client)
    assert res.status_code == 403 and status in res.json()["detail"]
    assert status_of(contractor) == status
    assert not stored_files(f"contractors/{contractor['id']}/")


@changes
def test_changes_are_off_in_the_demo(applicant_client, contractor, monkeypatch, change):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert change(applicant_client).status_code == 403


def test_uploads_are_limited(applicant_client, contractor, monkeypatch):
    from app.modules.permits import contractor_self_routes

    assert 0 < contractor_self_routes.MAX_SELF_CONTRACTOR_DOCS <= 50
    monkeypatch.setattr(contractor_self_routes, "MAX_SELF_CONTRACTOR_DOCS", 1)
    both = during("SELECT 1 FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor["id"],),
                  *[lambda: send_coi(applicant_client)] * 2)
    assert sorted(r.status_code for r in both) == [201, 400]
    assert send_coi(applicant_client).status_code == 400
    assert len(stored_files(f"contractors/{contractor['id']}/")) == 1


def test_staff_get_at_most_two_mails_an_hour(applicant_client, contractor, monkeypatch):
    mail = catch_mail(monkeypatch)
    limit_rates(monkeypatch)
    for change in (rename, send_coi, rename, send_coi):
        assert change(applicant_client).status_code in (200, 201)
    assert [to for to, _, _ in mail] == ["permits_submitted"] * 2


def test_a_license_number_registered_meanwhile_is_refused(applicant_client):
    number = f"LIC-{uid()}"
    res, = during("INSERT INTO contractor_licenses (license_number, business_name) VALUES (%s, 'First')", (number,),
                  lambda: applicant_client.post(MINE, json={"license_number": number, "business_name": "Second"}))
    assert res.status_code == 409


def test_removing_the_coi_retires_every_certificate(admin_client):
    contractor = make_contractor(admin_client)["id"]
    url = f"/api/permits/contractors/{contractor}"
    ok(admin_client.post(f"{url}/coi", files={"file": ("coi.pdf", PDF, "application/pdf")}), 201)
    for category in ("COI", "Certificate of Insurance", "License"):
        sql("INSERT INTO contractor_documents (contractor_id, doc_category, filename, object_key) VALUES (%s, %s, 'old.pdf', %s)",
            contractor, category, f"contractors/{uid()}")
    ok(admin_client.delete(f"{url}/coi"))
    left = sql("SELECT jsonb_object_agg(doc_category, is_superseded), count(*) FROM contractor_documents WHERE contractor_id = %s", contractor)
    assert left == ({"COI": True, "Certificate of Insurance": True, "License": False}, 3)
    assert not stored_files(f"contractors/{contractor}/")


def set_email(client, verified):
    name, email = ok(client.get("/api/me"))["username"], f"{uid().lower()}@example.com"
    sql("UPDATE users SET email = %s, email_verified = %s WHERE username = %s", email, verified, name)
    return email


@pytest.mark.parametrize("verified", [True, False])
def test_a_registration_gets_the_verified_address_of_the_account(applicant_client, verified):
    email = set_email(applicant_client, verified)
    body = {"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders", "email": "someone@else.example"}
    mine = ok(applicant_client.post(MINE, json=body), 201)["contractor"]
    assert mine["email"] == (email if verified else "")


def test_contractors_can_only_change_to_their_verified_address(admin_client, applicant_client, contractor):
    email = set_email(applicant_client, True)
    ok(admin_client.patch(f"/api/permits/contractors/{contractor['id']}", json={"email": "office@oakridge.example"}))

    def after(**body):
        return ok(applicant_client.patch(MINE, json=body))["contractor"]["email"]

    assert after(phone="555-0100") == "office@oakridge.example"
    assert applicant_client.patch(MINE, json={"email": "someone@else.example"}).status_code == 400
    assert after(email=email) == email


def test_reminders_wait_until_staff_have_reviewed_the_registration(admin_client, applicant_client, contractor, monkeypatch):
    email = set_email(applicant_client, True)
    mail = catch_mail(monkeypatch)

    def reminded():
        mail.clear()
        ok(admin_client.post("/api/permits/contractors/send-reminders"))
        return [to for to, _, _ in mail].count([email])

    ok(applicant_client.patch(MINE, json={"email": email, "insurance_expires_at": "2020-01-01"}))
    assert reminded() == 0
    ok(admin_client.patch(f"/api/permits/contractors/{contractor['id']}", json={"status": "active"}))
    assert reminded() == 1
