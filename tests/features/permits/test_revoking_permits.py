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

"""Staff revoke a permit that is in force, say why, and can reinstate one that was revoked in error."""

import pytest

from app import ai_assistant
from app.ai_assistant import confirmations
from app.text.words import in_sentence
from tests.support.days import day
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail, make_expiring_license, permit_with_status, set_status, sign_up
from tests.support.questions import agree, question

WHY = "The work does not match the approved plans."
BACK = "Inspector read the wrong lot."
ADMIN = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}


def revoke(client, permit, reason=WHY):
    return agree(client, "POST", f"/api/permits/{permit['id']}/revoke", reason=reason)


def reinstate(client, permit, reason=BACK):
    return agree(client, "POST", f"/api/permits/{permit['id']}/reinstate", reason=reason)


def stored(permit):
    return tuple(sql("SELECT status, revocation_reason, revoked_from_status FROM permits WHERE id = %s", permit["id"]))


def refused(res, status, words):
    assert res.status_code == status, res.text
    assert words in res.text


def logged(permit, action):
    from app.db import pool

    with pool.connection() as conn:
        rows = conn.execute("SELECT actor_username, note FROM permit_activity_log WHERE permit_id = %s AND action = %s",
                            (permit["id"], action)).fetchall()
    return [tuple(r) for r in rows]


def audited(permit):
    return sql("SELECT array_agg(summary) FROM core_audit_log WHERE action = 'permit.status_changed' AND summary LIKE %s",
               f"{permit['permit_number']}:%%")[0]


@pytest.fixture()
def issued(admin_client, applicant_client):
    return permit_with_status(admin_client, applicant_client, "issued")


@pytest.mark.parametrize("was", ["approved", "issued"])
def test_a_permit_in_force_is_revoked_and_can_be_reinstated(admin_client, applicant_client, was):
    permit = permit_with_status(admin_client, applicant_client, was)
    other = permit_with_status(admin_client, applicant_client, "closed")

    answer = ok(revoke(admin_client, permit, f"  {WHY}  "))
    assert (answer["status"], answer["revocation_reason"], answer["revoked_from_status"]) == ("revoked", WHY, was)
    assert stored(permit) == ("revoked", WHY, was)
    assert stored(other) == ("closed", "", "")
    assert logged(permit, "Revoked") == [("admin", WHY)]
    assert f"{permit['permit_number']}: {was} -> revoked. Reason: {WHY}" in audited(permit)

    # The holder reads why, but not what it would go back to.
    theirs = ok(applicant_client.get(f"/api/permits/{permit['id']}"))
    assert (theirs["revocation_reason"], theirs["revoked_from_status"]) == (WHY, "")

    back = ok(reinstate(admin_client, permit))
    assert (back["status"], back["revocation_reason"], back["revoked_from_status"]) == (was, "", "")
    assert stored(permit) == (was, "", "")
    assert stored(other) == ("closed", "", "")
    assert logged(permit, "Reinstated") == [("admin", BACK)]
    assert f"{permit['permit_number']}: revoked -> {was}. Reason: {BACK}" in audited(permit)


def test_a_reinstated_permit_is_not_issued_anew(admin_client, issued):
    sql("UPDATE permit_types SET expiration_rule = 'one_year' WHERE id = %s", issued["permit_type_id"])
    ok(revoke(admin_client, issued))
    step = sql("SELECT status FROM permit_workflow_steps WHERE permit_id = %s", issued["id"])
    back = ok(reinstate(admin_client, issued))
    assert (back["status"], back["expires_at"]) == ("issued", None)
    assert sql("SELECT status FROM permit_workflow_steps WHERE permit_id = %s", issued["id"]) == step


def test_both_need_a_written_reason(admin_client, issued):
    set_applicant = "UPDATE permits SET applicant_email = 'holder@example.com', applicant_email_set_by = 'admin' WHERE id = %s"
    sql(set_applicant, issued["id"])
    ok(admin_client.post(f"/api/permits/{issued['id']}/inspections", json={"inspection_type": "Framing", "scheduled_date": day()}), 201)
    asked = question(admin_client.post(f"/api/permits/{issued['id']}/revoke"))
    assert asked["title"] == f"Revoke permit {issued['permit_number']}?" and "the applicant can read it" in asked["reason"]
    assert "1 inspection still to come will be cancelled." in asked["because"]
    assert not any("would renew it" in line for line in asked["because"])
    assert stored(issued) == ("issued", "", "")
    ok(revoke(admin_client, issued))
    asked = question(admin_client.post(f"/api/permits/{issued['id']}/reinstate"))
    assert "The permit goes back to Issued." in asked["because"][0] and "the applicant cannot" in asked["reason"]
    assert stored(issued) == ("revoked", WHY, "issued")


def test_only_staff_who_manage_permits_may_do_either(admin_client, applicant_client, api_app, issued):
    clerk = sign_up(api_app, "non_admin_staff")
    for client in (applicant_client, clerk):
        assert revoke(client, issued).status_code == 403
    ok(revoke(admin_client, issued))
    for client in (applicant_client, clerk):
        assert reinstate(client, issued).status_code == 403


@pytest.mark.parametrize(
    "status", ["draft", "submitted", "under_review", "needs_info", "denied", "closed", "revoked", "withdrawn", "expired", "cancelled"]
)
def test_only_an_approved_or_issued_permit_can_be_revoked(admin_client, applicant_client, status):
    permit = permit_with_status(admin_client, applicant_client, status)
    refused(revoke(admin_client, permit), 409, "Only an approved or issued permit can be revoked.")
    assert stored(permit) == (status, "", "")


def test_only_a_permit_that_staff_revoked_can_be_reinstated(admin_client, issued):
    refused(reinstate(admin_client, issued), 409, "Only a revoked permit can be reinstated.")
    set_status(issued, "revoked")  # as an older cancelled purchase or an import left it
    refused(reinstate(admin_client, issued), 409, "Only a permit that staff revoked here")
    assert stored(issued) == ("revoked", "", "")


def test_a_missing_permit_is_not_found(admin_client):
    assert revoke(admin_client, {"id": 999999}).status_code == 404


def test_the_status_of_a_revoked_permit_changes_only_by_reinstating(admin_client, issued):
    ok(revoke(admin_client, issued))
    for status in ("submitted", "approved", "issued", "denied", "closed", "withdrawn"):
        res = admin_client.patch(f"/api/permits/{issued['id']}", json={"status": status})
        refused(res, 409, "This permit is revoked.")
    assert agree(admin_client, "PATCH", f"/api/permits/{issued['id']}", json={"status": "revoked"}).status_code == 400
    assert stored(issued) == ("revoked", WHY, "issued")
    ok(admin_client.patch(f"/api/permits/{issued['id']}", json={"review_notes": "Kept on file."}))


def test_nobody_is_sent_to_a_revoked_permit(admin_client, applicant_client, issued):
    url = f"/api/permits/{issued['id']}/inspections"
    ok(admin_client.post(url, json={"inspection_type": "Final", "scheduled_date": day()}), 201)
    ok(revoke(admin_client, issued))

    [visit] = ok(admin_client.get(f"/api/permits/{issued['id']}"))["inspections"]
    assert visit["result"] == "cancelled"
    refused(admin_client.post(url, json={"inspection_type": "Again"}), 409, "This permit is revoked")
    refused(applicant_client.post(url, json={"inspection_type": "Again"}), 409, "This permit is revoked")
    refused(admin_client.patch(f"{url}/{visit['id']}", json={"result": "scheduled"}), 409, "This permit is revoked")
    # What happened before can still be written down.
    ok(admin_client.patch(f"{url}/{visit['id']}", json={"notes": "Seen on site"}))
    ok(admin_client.post(url, json={"inspection_type": "Footing", "result": "passed"}), 201)

    ok(reinstate(admin_client, issued))
    ok(admin_client.patch(f"{url}/{visit['id']}", json={"result": "scheduled"}))


def test_the_public_sees_the_status_and_never_the_reason(admin_client, anon_client, issued):
    ok(revoke(admin_client, issued))
    code = sql("SELECT verify_code FROM permits WHERE id = %s", issued["id"])[0]
    page = anon_client.get(f"/api/permits/public/verify?code={code}")
    assert "Status now: Revoked." in page.text
    lookup = anon_client.get(f"/api/permits/public/lookup?q={issued['permit_number']}")
    assert lookup.json()[0]["status"] == "revoked"
    for res in (page, lookup):
        assert WHY not in res.text
    assert admin_client.get(f"/api/permits/{issued['id']}/certificate-of-occupancy").status_code == 400


def test_the_holder_the_staff_and_the_webhooks_hear_of_it(admin_client, issued, monkeypatch):
    sql("INSERT INTO outbound_webhooks (name, target_url, events) "
        "VALUES ('Hook', 'https://hooks.example.com/a', '[\"permit.status_changed\"]'::jsonb)")
    sql("UPDATE permits SET applicant_email = 'holder@example.com', applicant_email_set_by = 'admin' WHERE id = %s", issued["id"])
    sent = catch_mail(monkeypatch)

    def holders():
        return [body for to, subject, body in sent if to == ["holder@example.com"]]

    def staffs():
        return [(subject, body) for to, subject, body in sent if to == "permits_activity"]

    def hooks():
        return sql("SELECT count(*) FROM core_outbox WHERE kind = 'webhook' AND label = 'permit.status_changed'")[0]

    ok(revoke(admin_client, issued))
    [mail] = holders()
    assert "the city has revoked the permit" in mail
    assert f"Reason for the revocation:\n{WHY}" in mail
    assert "withdrawn" not in mail
    [(subject, body)] = staffs()
    assert subject.endswith("Permit Revoked") and f"Reason: {WHY}" in body
    assert hooks() == 1

    sent.clear()
    ok(reinstate(admin_client, issued))
    [mail] = holders()
    assert "The city has withdrawn the revocation of your permit" in mail and "It is issued again." in mail
    assert BACK not in mail and WHY not in mail
    [(subject, body)] = staffs()
    assert subject.endswith("Permit Reinstated") and f"Reason: {BACK}" in body
    assert hooks() == 2


def test_an_ordinary_status_email_does_not_speak_of_revocation(admin_client, issued, monkeypatch):
    sql("UPDATE permits SET applicant_email = 'holder@example.com', applicant_email_set_by = 'admin', "
        "review_notes = 'See the file.' WHERE id = %s", issued["id"])
    sent = catch_mail(monkeypatch)
    ok(agree(admin_client, "PATCH", f"/api/permits/{issued['id']}", json={"status": "denied"}))
    [mail] = [body for to, _, body in sent if to == ["holder@example.com"]]
    assert "Notes from the city:\nSee the file." in mail
    assert "revocation" not in mail


def test_a_payment_does_not_issue_a_revoked_permit(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    set_status(permit, "approved")
    sql("UPDATE permit_types SET pricing_mode = 'fixed_instant', auto_issue_on_payment = TRUE WHERE id = %s",
        permit["permit_type_id"])
    ok(revoke(admin_client, permit))
    ok(admin_client.post(f"/api/permits/{permit['id']}/fees",
                         json={"entry_type": "payment", "description": "Check", "amount_dollars": 100}), 201)
    assert stored(permit)[0] == "revoked"
    refused(applicant_client.post("/api/payments/checkout", json={"item_type": "permit", "item_id": permit["id"]}), 400, "")
    # The money can still be given back.
    ok(agree(admin_client, "POST", f"/api/permits/{permit['id']}/fees",
                         json={"entry_type": "refund", "description": "Returned", "amount_dollars": 100}), 201)


# ------------------------------------------------------------------ renewal bills


def billed_license(admin, applicant):
    """A license that is due, with its renewal bill."""
    permit_id, year = make_expiring_license(admin, applicant)
    ok(agree(admin, "POST", "/api/permits/renewals/generate", json={"send_emails": False}))
    return {"id": permit_id}, f"REN-LIC-{permit_id}-{year}"


def renewal_of(admin, permit, status="issued"):
    renewal = ok(agree(admin, "POST", f"/api/permits/{permit['id']}/renew"), 201)
    set_status(renewal, status)
    return renewal


def bill(reference):
    return sql("SELECT payment_status FROM municipal_bills WHERE reference_number = %s", reference)[0]


def bill_notes(action, reference):
    return sql("SELECT array_agg(summary) FROM core_audit_log WHERE action = %s AND summary LIKE %s",
               action, f"{reference}:%%")[0]


@pytest.mark.parametrize(("paid", "reopened"), [(0, "unpaid"), (2500, "partial")])
def test_the_bill_to_renew_a_revoked_license_is_waived_until_it_is_reinstated(admin_client, applicant_client, paid, reopened):
    license_, reference = billed_license(admin_client, applicant_client)
    other, other_reference = billed_license(admin_client, applicant_client)
    sql("UPDATE municipal_bills SET amount_paid_cents = %s, payment_status = %s WHERE reference_number = %s", paid, reopened, reference)

    ok(revoke(admin_client, license_))
    assert (bill(reference), bill(other_reference)) == ("waived", "unpaid")
    kept = f"; ${paid / 100:.2f} already paid stays recorded" if paid else ""
    assert bill_notes("bill.waived", reference) == [f"{reference}: waived, this license was revoked{kept}"]
    assert sql("SELECT amount_paid_cents FROM municipal_bills WHERE reference_number = %s", reference)[0] == paid

    ok(reinstate(admin_client, license_))
    assert (bill(reference), bill(other_reference)) == (reopened, "unpaid")
    assert bill_notes("bill.reopened", reference) == [f"{reference}: open again, the permit was reinstated"]


def test_a_bill_that_staff_waived_stays_waived(admin_client, applicant_client):
    license_, reference = billed_license(admin_client, applicant_client)
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE reference_number = %s", reference)
    ok(revoke(admin_client, license_))
    ok(reinstate(admin_client, license_))
    assert bill(reference) == "waived"


def test_revoking_a_renewal_is_final_until_it_is_reinstated(admin_client, applicant_client):
    license_, reference = billed_license(admin_client, applicant_client)
    renewal = renewal_of(admin_client, license_)

    ok(revoke(admin_client, renewal))
    assert bill(reference) == "waived"
    refused(agree(applicant_client, "POST", f"/api/permits/{license_['id']}/renew"), 403, "Contact City Hall")

    ok(reinstate(admin_client, renewal))
    assert bill(reference) == "unpaid"
    assert ok(applicant_client.get(f"/api/permits/{license_['id']}"))["renewal_revoked"] is False


@pytest.mark.parametrize("first", ["license", "renewal"])
def test_the_bill_stays_waived_while_the_license_or_its_renewal_is_revoked(admin_client, applicant_client, first):
    license_, reference = billed_license(admin_client, applicant_client)
    renewal = renewal_of(admin_client, license_)
    ok(revoke(admin_client, license_))
    ok(revoke(admin_client, renewal))
    order = (license_, renewal) if first == "license" else (renewal, license_)
    ok(reinstate(admin_client, order[0]))
    assert bill(reference) == "waived"
    ok(reinstate(admin_client, order[1]))
    assert bill(reference) == "unpaid"


def test_a_revoked_renewal_is_not_reinstated_beside_a_newer_one(admin_client, applicant_client):
    license_, _ = billed_license(admin_client, applicant_client)
    old = renewal_of(admin_client, license_)
    ok(revoke(admin_client, old))
    newer = renewal_of(admin_client, license_, "closed")
    refused(reinstate(admin_client, old), 409, f"Another renewal ({newer['permit_number']})")
    assert stored(old)[0] == "revoked"
    set_status(newer, "denied")  # it never took effect
    ok(reinstate(admin_client, old))


# ------------------------------------------------------------------ renewals that wait for a decision


@pytest.mark.parametrize("waiting", ["draft", "submitted", "under_review", "needs_info"])
def test_a_renewal_waiting_for_a_decision_is_denied_with_the_license(admin_client, applicant_client, monkeypatch, waiting):
    license_, reference = billed_license(admin_client, applicant_client)
    other, _ = billed_license(admin_client, applicant_client)
    others = renewal_of(admin_client, other, "submitted")
    renewal = renewal_of(admin_client, license_, "submitted")
    url = f"/api/permits/{renewal['id']}"
    ok(admin_client.post(f"{url}/inspections", json={"inspection_type": "Premises", "scheduled_date": day()}), 201)
    ok(agree(admin_client, "POST", f"{url}/fees", json={"entry_type": "payment", "description": "Check", "amount_dollars": 100}), 201)
    set_status(renewal, waiting)
    sent = catch_mail(monkeypatch)

    asked = question(admin_client.post(f"/api/permits/{license_['id']}/revoke"))["because"]
    assert f"{renewal['permit_number']} would renew it and will be denied." in asked
    ok(revoke(admin_client, license_))

    note = f"The license that this application renews, {sql('SELECT permit_number FROM permits WHERE id = %s', license_['id'])[0]}, was revoked."
    denied = ok(admin_client.get(url))
    assert (denied["status"], denied["review_notes"]) == ("denied", note)
    assert [i["result"] for i in denied["inspections"]] == ["cancelled"]
    assert [e["amount_cents"] for e in denied["fee_entries"] if e["entry_type"] == "payment"] == [10000]
    assert f"{renewal['permit_number']}: {in_sentence('permit_status', waiting)} -> denied" in audited(renewal)
    assert logged(renewal, "Status -> denied") == [("admin", note)]
    [mail] = [body for _, subject, body in sent if subject.endswith(f"Permit {renewal['permit_number']}: Denied")]
    assert f"Notes from the city:\n{note}" in mail
    assert stored(others)[0] == "submitted"
    assert ok(admin_client.get(f"/api/permits/{others['id']}"))["review_notes"] == ""

    # Reinstating does not bring the application back. The license is due again instead.
    ok(reinstate(admin_client, license_))
    assert stored(renewal)[0] == "denied"
    assert bill(reference) == "unpaid"
    due = ok(admin_client.get("/api/permits/renewals/upcoming"))["items"]
    assert license_["id"] in [i["source_id"] for i in due if i["category"] == "business_license"]
    ok(agree(applicant_client, "POST", f"/api/permits/{license_['id']}/renew"), 201)


@pytest.mark.parametrize("decided", ["approved", "issued", "closed", "withdrawn", "expired", "cancelled"])
def test_a_renewal_already_decided_is_left_as_it_is(admin_client, applicant_client, decided):
    license_, _ = billed_license(admin_client, applicant_client)
    renewal = renewal_of(admin_client, license_, decided)
    asked = question(admin_client.post(f"/api/permits/{license_['id']}/revoke"))["because"]
    assert not any("would renew it" in line for line in asked)
    ok(revoke(admin_client, license_))
    assert stored(renewal)[0] == decided


# ------------------------------------------------------------------ the assistant


@pytest.mark.parametrize(("status", "asked"), [("issued", "revoked"), ("revoked", "issued"), ("revoked", "approved")])
def test_the_assistant_neither_revokes_nor_reinstates(admin_client, issued, status, asked):
    if status == "revoked":
        ok(revoke(admin_client, issued))
    before = stored(issued)
    args = {"permit_number": issued["permit_number"], "status": asked}

    pending = []
    proposed = confirmations.propose_action("update_permit_status", args, ADMIN, pending)
    assert pending == []
    assert "on its page, with a written reason" in str(proposed)
    done = ai_assistant.execute_tool("update_permit_status", args, ADMIN)[0]
    assert not done.get("ok")
    assert stored(issued) == before


def test_the_assistant_still_changes_other_statuses(issued):
    pending = []
    confirmations.propose_action("update_permit_status", {"permit_number": issued["permit_number"], "status": "closed"}, ADMIN, pending)
    assert len(pending) == 1
