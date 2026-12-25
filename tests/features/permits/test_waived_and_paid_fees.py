"""A fee covered partly by a waiver or a lowered fee counts only the money actually paid."""
import uuid

import pytest

from tests.support.payments import ok, sql


def _permit(admin, fee_cents: int = 10000) -> int:
    tag = uuid.uuid4().hex[:8]
    ptype = ok(admin.post(
        "/api/permits/admin/types",
        json={"name": f"Waived {tag}", "pricing_mode": "fixed_instant", "base_fee_cents": fee_cents},
    ), 201)
    use = ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype["id"], "name": f"Use {tag}"}), 201)
    return ok(admin.post("/api/permits", json={
        "permit_type_id": ptype["id"], "permit_use_id": use["id"], "applicant_name": "Waiver Tester",
        "property_address": f"{tag} Ledger Way", "accepted_terms": True,
    }), 201)["id"]


def _add(admin, pid, entry_type, dollars) -> dict:
    body = {"entry_type": entry_type, "amount_dollars": dollars, "description": entry_type.title()}
    return ok(admin.post(f"/api/permits/{pid}/fees", json=body), 201)


def _totals(permit) -> tuple[int, int]:
    return permit["fee_summary"]["payments_cents"], permit["fee_summary"]["balance_due_cents"]


def _payments(permit) -> list[int]:
    return [e["amount_cents"] for e in permit["fee_entries"] if e["entry_type"] == "payment"]


def _waived_then_paid(admin) -> tuple[int, dict]:
    pid = _permit(admin)
    _add(admin, pid, "waiver", 60)
    return pid, _add(admin, pid, "payment", 40)


def test_a_waived_amount_is_not_counted_as_received(admin_client):
    _, permit = _waived_then_paid(admin_client)
    assert permit["payment_status"] == "paid"
    assert _totals(permit) == (4000, 0)


def test_a_lowered_fee_is_not_counted_as_received(admin_client):
    pid = _permit(admin_client)
    ok(admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$40.00"}))
    assert _totals(_add(admin_client, pid, "payment", 40)) == (4000, 0)


def test_a_refund_cannot_exceed_the_money_paid_on_a_partly_waived_fee(admin_client):
    pid, _ = _waived_then_paid(admin_client)
    res = admin_client.post(f"/api/permits/{pid}/fees", json={"entry_type": "refund", "amount_dollars": 41, "description": "Back"})
    assert res.status_code == 400 and "$40.00" in res.json()["detail"], res.text
    assert _totals(_add(admin_client, pid, "refund", 40)) == (0, 4000)


def test_a_recalculation_records_no_payment_for_a_waived_amount(admin_client):
    pid, _ = _waived_then_paid(admin_client)
    permit = ok(admin_client.post(f"/api/permits/{pid}/fees/calculate", json={
        "square_feet": 1000, "rate_per_sqft": 0.5, "plan_review_pct": 0, "add_to_ledger": True,
    }))
    assert _payments(permit) == [4000]
    assert _totals(permit)[0] == 4000


def test_a_fee_added_later_does_not_raise_the_money_received(admin_client):
    pid, _ = _waived_then_paid(admin_client)
    assert _totals(_add(admin_client, pid, "fee", 50)) == (4000, 5000)
    ok(admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$200.00"}))
    assert _totals(ok(admin_client.get(f"/api/permits/{pid}"))) == (4000, 10000)


def test_marking_a_fee_paid_records_only_what_was_not_waived(admin_client):
    pid = _permit(admin_client)
    permit = _add(admin_client, pid, "waiver", 60)
    fee = next(e for e in permit["fee_entries"] if e["entry_type"] == "fee")
    permit = ok(admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json={"status": "paid"}))
    assert _payments(permit) == [4000]
    assert _totals(permit) == (4000, 0)


@pytest.mark.parametrize("change", ["remove", "shrink"])
def test_taking_back_a_waiver_leaves_the_rest_owed(admin_client, change):
    pid, permit = _waived_then_paid(admin_client)
    waiver = next(e for e in permit["fee_entries"] if e["entry_type"] == "waiver")
    url = f"/api/permits/{pid}/fees/{waiver['id']}"
    if change == "remove":
        permit, owed = ok(admin_client.delete(url)), 6000
    else:
        permit, owed = ok(admin_client.patch(url, json={"amount_dollars": 10})), 5000
    assert _totals(permit) == (4000, owed)
    assert permit["payment_status"] == "unpaid"


def test_raising_a_paid_fee_leaves_the_increase_owed(admin_client):
    pid = _permit(admin_client)
    permit = _add(admin_client, pid, "payment", 100)
    fee = next(e for e in permit["fee_entries"] if e["entry_type"] == "fee")
    permit = ok(admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json={"amount_dollars": 150}))
    assert _totals(permit) == (10000, 5000)


def _marked_paid_without_a_payment(admin) -> int:
    pid = _permit(admin)
    sql("UPDATE permit_fee_entries SET status = 'paid', paid_at = now() WHERE permit_id = %s", pid)
    sql("UPDATE permits SET payment_status = 'paid' WHERE id = %s", pid)
    return pid


@pytest.mark.parametrize("entry_type, dollars, expected", [
    ("waiver", 30, (10000, 0)), ("payment", 20, (12000, 0)), ("refund", 100, (0, 10000)),
])
def test_a_fee_marked_paid_without_a_payment_still_counts(admin_client, entry_type, dollars, expected):
    pid = _marked_paid_without_a_payment(admin_client)
    assert _totals(ok(admin_client.get(f"/api/permits/{pid}"))) == (10000, 0)
    assert _totals(_add(admin_client, pid, entry_type, dollars)) == expected


def test_a_recalculation_keeps_money_from_a_fee_marked_paid(admin_client):
    pid = _marked_paid_without_a_payment(admin_client)
    permit = ok(admin_client.post(f"/api/permits/{pid}/fees/calculate", json={
        "square_feet": 1000, "rate_per_sqft": 0.5, "plan_review_pct": 0, "add_to_ledger": True,
    }))
    assert _payments(permit) == [10000]
    assert _totals(permit) == (10000, 40000)
