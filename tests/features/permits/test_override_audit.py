"""The audit log says who overrode what was holding a permit back, and what else they changed."""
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
    patch(clerk("permits.manage"), permit, "issued", override_gates=True)
    (who, *what), = audits("permits.gates_override")
    assert who.startswith("clerk_") and what == ["permits.gates_override", "permits", str(permit["id"])]
    assert summaries("permits.gates_override") == [
        f"Issued {permit['permit_number']} although prerequisite permit(s) not approved: {first['permit_number']}; "
        "escrow deposit of $500.00 not received"
    ]


def test_a_gate_override_that_overrode_nothing_is_not_recorded(admin_client, applicant_client):
    clear, _ = held_permit(admin_client, applicant_client)
    patch(admin_client, clear, "issued", override_gates=True)
    held, _ = held_permit(admin_client, applicant_client, escrow_cents=50000)
    patch(admin_client, held, "approved", override_gates=True)  # the gates are on issuance only
    assert audits("permits.gates_override") == []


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
