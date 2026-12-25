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
