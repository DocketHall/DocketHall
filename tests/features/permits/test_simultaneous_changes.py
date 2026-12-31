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
from tests.support.permits import attach, catch_mail, during, make_expiring_license, permit_with_status, stored_files, together
from tests.support.questions import agree

STATUS = "UPDATE permits SET status = %s WHERE id = %s"


def add_fee(client, permit):
    return agree(client, "POST", f"/api/permits/{permit['id']}/fees", json={"entry_type": "fee", "description": "Review", "amount_dollars": 10})


def fee_entry(admin, permit):
    return ok(add_fee(admin, permit), 201)["fee_entries"][-1]


@pytest.mark.parametrize("kind", ["inspections", "messages", "links", "documents"])
def test_two_requests_cannot_both_take_the_last_place(admin_client, applicant_client, monkeypatch, kind):
    from app.modules.permits import link_routes, messages
    from app.modules.permits.documents import documents
    from app.modules.permits.inspections import visits as inspections

    monkeypatch.setattr(inspections, "_MAX_INSPECTIONS_PER_PERMIT", 1)
    monkeypatch.setattr(messages, "_MAX_MESSAGES_PER_PERMIT", 1)
    monkeypatch.setattr(link_routes, "_MAX_LINKS_PER_PERMIT", 1)
    monkeypatch.setattr(documents, "MAX_DOCS_PER_PERMIT", 1)
    permit = permit_with_status(admin_client, applicant_client, "issued")
    others = iter([make_permit(admin_client, applicant_client)["id"] for _ in range(2)])
    url = f"/api/permits/{permit['id']}/{kind}"

    def send():
        if kind == "documents":
            return attach(applicant_client, permit)
        body = {"inspections": {"inspection_type": "Framing"}, "messages": {"body": "Hello"}}.get(kind)
        return applicant_client.post(url, json=body or {"related_permit_id": next(others), "relationship": "related"})

    answers = sorted(r.status_code for r in together(permit, send, send))
    assert answers == [200 if kind == "links" else 201, 429]


@pytest.mark.parametrize("action", ["add", "change", "delete", "calculate"])
def test_fees_cannot_change_on_a_permit_closed_meanwhile(admin_client, applicant_client, action):
    permit = make_permit(admin_client, applicant_client)
    entry = fee_entry(admin_client, permit)
    url = f"/api/permits/{permit['id']}/fees"
    call = {
        "add": lambda: add_fee(admin_client, permit),
        "change": lambda: admin_client.patch(f"{url}/{entry['id']}", json={"amount_dollars": 5}),
        "delete": lambda: agree(admin_client, "DELETE", f"{url}/{entry['id']}"),
        "calculate": lambda: admin_client.post(f"{url}/calculate", json={"square_feet": 100, "add_to_ledger": True}),
    }[action]
    before = sql("SELECT count(*), sum(amount_cents) FROM permit_fee_entries WHERE permit_id = %s", permit["id"])
    assert during(STATUS, ("closed", permit["id"]), call)[0].status_code == 409
    assert sql("SELECT count(*), sum(amount_cents) FROM permit_fee_entries WHERE permit_id = %s", permit["id"]) == before


@pytest.mark.parametrize("action", ["patch", "delete"])
def test_a_fee_that_becomes_an_online_payment_meanwhile_is_protected(admin_client, applicant_client, action):
    permit = make_permit(admin_client, applicant_client)
    entry = fee_entry(admin_client, permit)
    url = f"/api/permits/{permit['id']}/fees/{entry['id']}"
    res, = during("UPDATE permit_fee_entries SET payment_method = 'stripe' WHERE id = %s", (entry["id"],),
                  lambda: admin_client.request(action, url, json={"amount_dollars": 1} if action == "patch" else None))
    assert res.status_code == 409
    assert sql("SELECT amount_cents FROM permit_fee_entries WHERE id = %s", entry["id"]) == (1000,)


def test_a_file_for_a_permit_closed_during_the_upload_is_not_kept(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    res, = during(STATUS, ("closed", permit["id"]), lambda: attach(applicant_client, permit))
    assert res.status_code == 400
    assert not stored_files(f"permits/{permit['id']}/")


def test_a_draft_is_submitted_once(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)

    def submit():
        return applicant_client.post(f"/api/permits/{draft['id']}/submit")

    assert sorted(r.status_code for r in together(draft, submit, submit)) == [200, 400]


def test_a_draft_submitted_meanwhile_is_not_deleted(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    res, = during(STATUS, ("submitted", draft["id"]), lambda: agree(applicant_client, "DELETE", f"/api/permits/{draft['id']}"))
    assert res.status_code == 403
    assert sql("SELECT status FROM permits WHERE id = %s", draft["id"]) == ("submitted",)


def test_the_same_status_change_is_logged_once(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)

    def approve():
        return admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "approved"})

    assert [r.status_code for r in together(permit, approve, approve)] == [200, 200]
    assert sql("SELECT count(*) FROM permit_activity_log WHERE permit_id = %s AND action = 'Status -> approved'", permit["id"]) == (1,)


def test_an_inspection_update_that_fails_midway_changes_nothing(admin_client, applicant_client, monkeypatch):
    from app.modules.permits.inspections import visits as inspections

    permit = permit_with_status(admin_client, applicant_client, "issued")
    url = f"/api/permits/{permit['id']}/inspections"
    ok(admin_client.post(url, json={"inspection_type": "Framing"}), 201)
    inspection, before = sql("SELECT id, result FROM permit_inspections WHERE permit_id = %s", permit["id"])

    def fail(*_, **__):
        raise RuntimeError("no audit log")

    monkeypatch.setattr(inspections, "record_audit", fail)
    with pytest.raises(RuntimeError, match="no audit log"):
        admin_client.patch(f"{url}/{inspection}", json={"result": "failed", "notes": "Ties missing"})
    assert before != "failed"
    assert sql("SELECT result FROM permit_inspections WHERE id = %s", inspection) == (before,)
    assert sql("SELECT count(*) FROM permit_activity_log WHERE permit_id = %s AND action = 'Inspection Updated'", permit["id"]) == (0,)


def test_a_permit_is_renewed_once(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")

    def renew():
        return agree(applicant_client, "POST", f"/api/permits/{permit['id']}/renew")

    assert sorted(r.status_code for r in together(permit, renew, renew)) == [201, 409]


def test_two_renewal_runs_bill_and_email_once(admin_client, applicant_client, monkeypatch):
    permit_id, year = make_expiring_license(admin_client, applicant_client)
    bill = f"REN-LIC-{permit_id}-{year}"
    mail = catch_mail(monkeypatch)
    res, = during("INSERT INTO municipal_bills (reference_number, bill_type, amount_due_cents) VALUES (%s, 'license', 10000)", (bill,),
                  lambda: agree(admin_client, "POST", "/api/permits/renewals/generate", json={}))
    run = ok(res)
    assert bill in [item["bill_reference"] for item in run["items"]]
    assert (run["created_bills"], run["emailed"]) == (0, 0)
    assert not mail


def test_a_parcel_added_meanwhile_keeps_its_details(admin_client, applicant_client):
    parcel_id = f"P-{uid()}"
    permit = make_permit(admin_client, applicant_client, parcel_id=parcel_id)
    res, = during("INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, '1 Assessor Way')", (parcel_id,),
                  lambda: attach(admin_client, permit, "Survey"))
    ok(res, 201)
    assert sql("SELECT p.address, count(s.id) FROM permit_parcels p LEFT JOIN property_surveys s ON s.property_id = p.id "
               "WHERE p.parcel_id = %s GROUP BY p.id", parcel_id) == ("1 Assessor Way", 1)
