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
"""When a contractor may work: the last day of a license, insurance or bond, and the approval by staff."""

import pytest

from tests.support.clock import set_clock
from tests.support.complaints import audits
from tests.support.payments import clerk, make_permit, ok, sql, uid
from tests.support.permits import catch_mail, make_contractor, sign_up

URL = "/api/permits/contractors"
PAPERS = {"license_expires_at": "License expired", "insurance_expires_at": "Liability insurance expired", "bond_expires_at": "Surety bond expired"}


def check(client, contractor):
    return ok(client.get(f"{URL}/check", params={"contractor_id": contractor["id"]}))


@pytest.mark.parametrize("paper", PAPERS)
def test_a_paper_is_good_through_its_last_day_in_the_city(admin_client, monkeypatch, paper):
    set_clock(monkeypatch, "2026-06-01T18:00:00+00:00")
    contractor = make_contractor(admin_client, **{paper: "2026-07-10"})
    for moment, soon, issues in (
        ("2026-06-10T04:59:59+00:00", False, []),  # 31 days ahead
        ("2026-06-10T05:00:00+00:00", True, []),
        ("2026-07-11T04:59:59+00:00", True, []),
        ("2026-07-11T05:00:00+00:00", False, [f"{PAPERS[paper]} on July 10, 2026"]),
    ):
        set_clock(monkeypatch, moment)
        found = check(admin_client, contractor)
        assert (found["compliant"], found["issues"], found["contractor"]["expiring_soon"]) == (not issues, issues, soon), moment


def test_a_permit_is_not_issued_to_a_contractor_whose_insurance_ended(admin_client, applicant_client, monkeypatch):
    set_clock(monkeypatch, "2026-07-10T18:00:00+00:00")  # residents apply while the insurance is current
    contractor = make_contractor(admin_client, insurance_expires_at="2026-07-10")
    permits = [make_permit(admin_client, applicant_client, fee="", contractor_id=contractor["id"]) for _ in range(2)]

    def issue(permit, **over):
        return admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued", **over})

    ok(issue(permits[0]))
    set_clock(monkeypatch, "2026-07-11T18:00:00+00:00")
    res = issue(permits[1])
    assert res.status_code == 400 and "Liability insurance expired on July 10, 2026" in res.json()["detail"]
    assert sql("SELECT status FROM permits WHERE id = %s", permits[1]["id"])[0] != "issued"
    unexplained = issue(permits[1], override_compliance=True)
    assert unexplained.status_code == 400 and unexplained.json()["detail"][0]["loc"] == ["body", "override_reason"]
    ok(issue(permits[1], override_compliance=True, override_reason="Renewal certificate is on its way"))


def test_a_contractor_with_no_insurance_is_warned_about_and_not_issued_a_permit(admin_client, applicant_client):
    contractor = make_contractor(admin_client, insurance_expires_at="")
    reason = "No liability insurance on record"
    assert (contractor["compliant"], contractor["compliance_issues"]) == (False, [reason])
    seen = check(applicant_client, contractor)
    assert (seen["compliant"], seen["issues"]) == (False, [reason])
    permit = make_permit(admin_client, applicant_client, fee="", contractor_id=contractor["id"])
    noted = sql("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = 'Contractor Compliance Warning'", permit["id"])
    assert noted[0] == reason
    counts = ok(admin_client.get("/api/permits/reports/summary"))["contractors"]
    assert (counts["compliant"], counts["blocked"]) == (0, 1)

    url = f"/api/permits/{permit['id']}"
    res = admin_client.patch(url, json={"status": "issued"})
    assert res.status_code == 400 and reason in res.json()["detail"]
    ok(admin_client.patch(url, json={"status": "issued", "override_compliance": True, "override_reason": "Self-insured"}))


def test_the_audit_log_names_who_overrode_contractor_compliance_and_why(admin_client, applicant_client):
    contractor = make_contractor(admin_client, insurance_expires_at="")
    permit = make_permit(admin_client, applicant_client, fee="", contractor_id=contractor["id"])
    body = {"status": "issued", "override_compliance": True, "override_reason": "Emergency repair"}
    ok(clerk("permits.manage").patch(f"/api/permits/{permit['id']}", json=body))
    (who, *what), = audits("permits.compliance_override")
    assert who.startswith("clerk_") and what == ["permits.compliance_override", "permits", str(permit["id"])]
    summary = sql("SELECT summary FROM core_audit_log WHERE action = 'permits.compliance_override'")[0]
    assert permit["permit_number"] in summary and "No liability insurance on record" in summary
    assert summary.endswith(". Reason: Emergency repair")


def test_an_override_that_overrode_nothing_is_not_recorded(admin_client, applicant_client):
    insured, uninsured = make_contractor(admin_client), make_contractor(admin_client, insurance_expires_at="")

    def patch(status, **over):
        permit = make_permit(admin_client, applicant_client, fee="", **over)
        ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": status, "override_compliance": True}))

    patch("issued", contractor_id=insured["id"])  # nothing wrong with the contractor
    patch("issued")  # no contractor
    patch("approved", contractor_id=uninsured["id"])  # the gate is on issuance only
    assert audits("permits.compliance_override") == []


def test_a_new_registration_counts_once_staff_approve_it(admin_client, applicant_client):
    mine = ok(applicant_client.post(f"{URL}/mine", json={"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders",
                                                       "insurance_expires_at": "2099-12-31"}), 201)["contractor"]

    def offered():
        return [c["id"] for c in ok(applicant_client.get(f"{URL}/registered"))]

    assert (mine["status"], mine["compliant"], offered()) == ("pending", False, [])
    assert check(admin_client, mine)["issues"] == ["The registration is waiting for city review"]
    ok(admin_client.patch(f"{URL}/{mine['id']}", json={"status": "active"}))
    assert (check(admin_client, mine)["compliant"], offered()) == (True, [mine["id"]])
    ok(admin_client.patch(f"{URL}/{mine['id']}", json={"status": "suspended"}))
    assert (check(admin_client, mine)["compliant"], offered()) == (False, [])
    assert admin_client.patch(f"{URL}/{mine['id']}", json={"status": "fine"}).status_code == 400


def pending(admin, **over):
    return make_contractor(admin, status="pending", email="oak@example.com", **over)


def refusal(res):
    assert res.status_code == 400, res.text
    (error,) = res.json()["detail"]
    assert error["loc"] == ["body", "license_expires_at"]
    return error["msg"]


def test_an_expired_license_cannot_be_approved(admin_client, monkeypatch):
    set_clock(monkeypatch, "2026-07-11T18:00:00+00:00")
    contractor = pending(admin_client, license_expires_at="2026-07-10")
    url = f"{URL}/{contractor['id']}"
    mail = catch_mail(monkeypatch)
    said = refusal(admin_client.patch(url, json={"status": "active"}))
    assert said.startswith("This license expired on July 10, 2026, so the registration cannot be approved.")
    assert sql("SELECT status FROM contractor_licenses WHERE id = %s", contractor["id"]) == ("pending",) and mail == []
    ok(admin_client.patch(url, json={"notes": "Called"}))  # other changes are still saved
    # Good through its last day, which may be entered with the approval.
    assert ok(admin_client.patch(url, json={"status": "active", "license_expires_at": "2026-07-11"}))["status"] == "active"
    set_clock(monkeypatch, "2026-07-12T18:00:00+00:00")
    ok(admin_client.patch(url, json={"notes": "Expired since"}))  # already active, so this approves nothing
    ok(admin_client.patch(url, json={"status": "suspended"}))
    refusal(admin_client.patch(url, json={"status": "active"}))


def test_a_contractor_is_not_added_as_active_with_an_expired_license(admin_client):
    body = {"license_number": "LIC-1", "business_name": "Oakridge Builders", "license_expires_at": "2020-01-01"}
    refusal(admin_client.post(URL, json=body))
    assert ok(admin_client.post(URL, json={**body, "status": "expired"}), 201)["status"] == "expired"


def test_the_approval_email_agrees_with_what_holds_a_permit(admin_client, monkeypatch):
    mail = catch_mail(monkeypatch)
    for papers in ({}, {"insurance_expires_at": ""}):
        contractor = pending(admin_client, **papers)
        ok(admin_client.patch(f"{URL}/{contractor['id']}", json={"status": "active"}))
    (_, approved, may_work), (_, held, why) = mail
    assert approved == "[DocketHall] Your contractor registration is approved"
    assert "You can now be chosen as the contractor on permit applications." in may_work
    assert "approved" not in held + why
    assert "permits cannot be issued to you yet:\n- No liability insurance on record\n" in why


def test_contractors_cannot_approve_themselves(applicant_client):
    ok(applicant_client.post(f"{URL}/mine", json={"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders", "status": "active"}), 201)
    ok(applicant_client.patch(f"{URL}/mine", json={"status": "active", "notes": "Approved", "phone": "555-010-0100"}))
    assert sql("SELECT status, notes, phone FROM contractor_licenses") == ("pending", "", "555-010-0100")


def test_only_licensing_staff_who_work_with_permits_manage_registrations(admin_client, applicant_client, anon_client, api_app):
    contractor = make_contractor(admin_client, notes="Private")
    one = f"{URL}/{contractor['id']}"
    calls = [("GET", URL, None), ("POST", URL, {"license_number": "X", "business_name": "X"}), ("PATCH", one, {"status": "suspended"}),
             ("DELETE", one, None), ("GET", f"{one}/permits", None), ("POST", f"{URL}/send-reminders", None)]
    clients = {anon_client: 401, applicant_client: 403, clerk("licensing.manage"): 403, clerk("permits.manage"): 403, sign_up(api_app): 403}
    for client, answer in clients.items():
        for method, path, body in calls:
            assert client.request(method, path, json=body).status_code == answer, (method, path)
    assert sql("SELECT status, (SELECT count(*) FROM contractor_licenses) FROM contractor_licenses") == ("active", 1)
    ok(clerk("licensing.manage", "permits.manage").patch(one, json={"status": "suspended"}))


def test_reminders_go_to_those_whose_papers_end_within_30_days(admin_client, monkeypatch):
    set_clock(monkeypatch, "2026-07-10T18:00:00+00:00")
    for name, last_day in (("ended", "2026-07-09"), ("today", "2026-07-10"), ("soon", "2026-08-09"), ("later", "2026-08-10"), ("none", "")):
        make_contractor(admin_client, email=f"{name}@example.com", insurance_expires_at=last_day)
    make_contractor(admin_client, insurance_expires_at="2026-07-09")  # has no address
    mail = catch_mail(monkeypatch)
    done = ok(admin_client.post(f"{URL}/send-reminders"))
    assert (done["sent_count"], done["skipped_count"]) == (4, 1)
    assert {to: "expired on July 9, 2026" in body for (to,), _, body in mail} == {
        "ended@example.com": True, "today@example.com": False, "soon@example.com": False, "none@example.com": False}
    assert [to for (to,), _, body in mail if "No liability insurance on record" in body] == ["none@example.com"]
