"""The audit log says who overrode what was holding a permit back, and what else they changed."""
import pytest
from fastapi import HTTPException

from tests.support.complaints import audits
from tests.support.payments import clerk, make_permit, ok, sql


def patch(client, permit, status, **body):
    return ok(client.patch(f"/api/permits/{permit['id']}", json={"status": status, **body}))


def summaries(action):
    row = sql("SELECT array_agg(summary ORDER BY id) FROM core_audit_log WHERE action = %s", action)
    return row[0] or []


def held_permit(admin, applicant, escrow_cents=0, prerequisite=False):
    """A permit held back by an escrow deposit, an unissued prerequisite, both or neither."""
    over = {"property_address": "10 Gate St"}
    first = None
    if prerequisite:
        first = make_permit(admin, applicant, fee="", **over)
        over["prerequisite_permit_id"] = first["id"]
    permit = make_permit(admin, applicant, fee="", **over)
    sql("UPDATE permits SET escrow_required_cents = %s WHERE id = %s", escrow_cents, permit["id"])
    return permit, first


def test_the_audit_log_names_who_issued_past_a_prerequisite_and_unpaid_escrow(admin_client, applicant_client):
    permit, first = held_permit(admin_client, applicant_client, escrow_cents=50000, prerequisite=True)
    patch(clerk("permits.manage"), permit, "issued", override_gates=True, override_reason=" Deposit is in the mail ")
    (who, *what), = audits("permits.gates_override")
    assert who.startswith("clerk_") and what == ["permits.gates_override", "permits", str(permit["id"])]
    assert summaries("permits.gates_override") == [
        f"Issued {permit['permit_number']} although prerequisite permit(s) not approved: {first['permit_number']}; "
        "escrow deposit of $500.00 not received. Reason: Deposit is in the mail"
    ]


def test_the_audit_log_says_what_was_unpaid_when_a_permit_was_issued_past_a_check(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$1,250.00")
    sql("UPDATE permits SET escrow_required_cents = 50000 WHERE id = %s", permit["id"])
    patch(admin_client, permit, "issued", override_gates=True, override_reason="Council said so")
    assert overrides_noted(permit) == [
        "Council said so (Overrode: escrow deposit of $500.00 not received; a balance of $1,250.00 was unpaid)"]
    assert "a balance of $1,250.00 was unpaid" in " ".join(summaries("permits.gates_override"))
    approved = make_permit(admin_client, applicant_client)
    patch(admin_client, approved, "issued")  # an unpaid fee alone holds nothing
    assert overrides_noted(approved) is None


def test_a_gate_override_that_overrode_nothing_is_not_recorded(admin_client, applicant_client):
    clear, _ = held_permit(admin_client, applicant_client)
    patch(admin_client, clear, "issued", override_gates=True)
    held, _ = held_permit(admin_client, applicant_client, escrow_cents=50000)
    patch(admin_client, held, "approved", override_gates=True)  # the gates are on issuance only
    assert audits("permits.gates_override") == []


def overrides_noted(permit):
    return sql("SELECT array_agg(note) FROM permit_activity_log WHERE permit_id = %s AND action = 'Issued With Override'", permit["id"])[0]


@pytest.mark.parametrize("reason", [{}, {"override_reason": None}, {"override_reason": "  "}])
@pytest.mark.parametrize("held_by", [{"escrow_cents": 50000}, {"prerequisite": True}])
def test_issuing_past_a_gate_needs_a_reason(admin_client, applicant_client, held_by, reason):
    permit, _ = held_permit(admin_client, applicant_client, **held_by)
    url = f"/api/permits/{permit['id']}"
    res = admin_client.patch(url, json={"status": "issued", "override_gates": True, "owner_name": "Sam Owner", **reason})
    assert res.status_code == 400
    assert res.json()["detail"] == [
        {"loc": ["body", "override_reason"], "msg": "Enter a reason for overriding the issuance checks.", "type": "value_error"}
    ]
    assert sql("SELECT status, owner_name FROM permits WHERE id = %s", permit["id"]) == ("submitted", permit["owner_name"])
    assert audits("permits.gates_override") == []


def test_only_staff_can_read_why_a_permit_was_issued_past_a_check(admin_client, applicant_client):
    permit, _ = held_permit(admin_client, applicant_client, escrow_cents=50000)
    out = patch(admin_client, permit, "issued", override_gates=True, override_reason="Council said so")
    noted = ["Council said so (Overrode: escrow deposit of $500.00 not received)"]
    assert overrides_noted(permit) == noted
    assert [e["note"] for e in out["activity_log"] if e["action"] == "Issued With Override"] == noted
    url = f"/api/permits/{permit['id']}"
    for seen in (applicant_client.get(url), applicant_client.get("/api/permits/mine")):
        assert seen.status_code == 200 and "Council said so" not in seen.text


def test_a_reason_is_not_kept_when_nothing_held_the_permit(admin_client, applicant_client):
    clear, _ = held_permit(admin_client, applicant_client)
    patch(admin_client, clear, "issued", override_gates=True, override_reason="Not needed")
    assert overrides_noted(clear) is None


def test_the_assistant_cannot_override_a_check(admin_client, applicant_client):
    from app.modules.permits.handlers import update_permit_status_tool

    permit, _ = held_permit(admin_client, applicant_client, escrow_cents=50000)
    with pytest.raises(HTTPException) as refused:
        update_permit_status_tool(
            {"permit_number": permit["permit_number"], "status": "issued", "override_gates": True, "override_reason": "Please"},
            {"id": 1, "username": "admin", "role": "admin", "permissions": ["permits.manage"]},
        )
    assert "escrow deposit" in refused.value.detail
    assert sql("SELECT status FROM permits WHERE id = %s", permit["id"])[0] == "submitted"


def closable_permit(admin, applicant, fee):
    permit = make_permit(admin, applicant, fee=fee)
    patch(admin, permit, "issued")
    return permit


def activity(permit):
    return sql("SELECT string_agg(action, ', ') FROM permit_activity_log WHERE permit_id = %s", permit["id"])[0]


def test_the_audit_log_names_who_closed_a_permit_with_money_owing(admin_client, applicant_client):
    permit = closable_permit(admin_client, applicant_client, "$100.00")
    patch(clerk("permits.manage"), permit, "closed", override_unpaid_balance=True)
    (who, *what), = audits("permits.balance_override")
    assert who.startswith("clerk_") and what == ["permits.balance_override", "permits", str(permit["id"])]
    assert summaries("permits.balance_override") == [
        f"Closed {permit['permit_number']} although a balance of $100.00 was unpaid"
    ]
    assert "Closed with Unpaid Balance Override" in activity(permit)


def test_a_balance_override_with_nothing_owing_is_not_recorded(admin_client, applicant_client):
    free = closable_permit(admin_client, applicant_client, "")
    patch(admin_client, free, "closed", override_unpaid_balance=True)
    paid = closable_permit(admin_client, applicant_client, "$100.00")
    payment = {"entry_type": "payment", "description": "Check", "amount_dollars": 100}
    ok(admin_client.post(f"/api/permits/{paid['id']}/fees", json=payment), 201)
    patch(admin_client, paid, "closed", override_unpaid_balance=True)
    assert audits("permits.balance_override") == []
    assert "Override" not in activity(paid)


def test_other_edits_sent_with_a_status_change_are_audited(admin_client, applicant_client):
    permit, _ = held_permit(admin_client, applicant_client)
    patch(admin_client, permit, "under_review", assigned_to="pat", owner_name="Sam Owner")
    patch(admin_client, permit, "approved", review_notes="Looks right")
    patch(admin_client, permit, "issued")  # nothing but the status
    number = permit["permit_number"]
    assert summaries("permit.updated") == [
        f"{number}: Assigned -> pat, Application Details Updated (owner name)",
        f"{number}: Review notes updated",
    ]
    assert len(summaries("permit.status_changed")) == 3
