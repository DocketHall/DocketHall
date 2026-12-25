"""Staff can override the assessed fee of a permit that already has fee entries, and change those entries."""
import uuid

import pytest

from tests.support.payments import ok, sql


def _priced_permit(admin) -> int:
    tag = uuid.uuid4().hex[:8]
    ptype = admin.post(
        "/api/permits/admin/types",
        json={"name": f"Priced {tag}", "pricing_mode": "fixed_instant", "base_fee_cents": 5000},
    )
    assert ptype.status_code == 201, ptype.text
    use = admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype.json()["id"], "name": f"Priced use {tag}"})
    assert use.status_code == 201, use.text
    res = admin.post(
        "/api/permits",
        json={
            "permit_type_id": ptype.json()["id"], "permit_use_id": use.json()["id"], "applicant_name": "Fee Tester",
            "property_address": f"{tag} Override Way", "accepted_terms": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_fee_override_changes_the_balance_and_keeps_the_history(admin_client):
    pid = _priced_permit(admin_client)
    for new_fee, cents in (("$100.00", 10000), ("30", 3000)):
        res = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": new_fee})
        assert res.status_code == 200, res.text
        permit = res.json()
        assert permit["fee_amount"] == f"${cents / 100:,.2f}"
        assert permit["fee_summary"]["balance_due_cents"] == cents
    entries = [(e["entry_type"], e["amount_cents"]) for e in permit["fee_entries"]]
    assert sorted(entries) == [("adjustment", -7000), ("adjustment", 5000), ("fee", 5000)]


def test_fee_override_refuses_an_amount_that_is_not_a_fee(admin_client):
    pid = _priced_permit(admin_client)
    for bad in ("", "0", "TBD"):
        assert admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": bad}).status_code == 400, bad
    permit = admin_client.get(f"/api/permits/{pid}").json()
    assert permit["fee_summary"]["balance_due_cents"] == 5000


def test_fee_override_shows_in_the_fee_report(admin_client):
    pid = _priced_permit(admin_client)
    assert admin_client.patch(f"/api/permits/{pid}", json={"status": "issued", "fee_amount": "$80.00"}).status_code == 200
    number = admin_client.get(f"/api/permits/{pid}").json()["permit_number"]
    year = int(admin_client.get(f"/api/permits/{pid}").json()["issued_at"][:4])
    rows = admin_client.get(f"/api/permits/reports/doli?year={year}").json()["rows"]
    assert next(r for r in rows if r["permit_number"] == number)["city_fee"] == 80.0


def _permit(admin, pid) -> dict:
    return ok(admin.get(f"/api/permits/{pid}"))


def _add_entry(admin, pid, entry_type, dollars, **over) -> dict:
    body = {"entry_type": entry_type, "amount_dollars": dollars, "description": "Entry", **over}
    return ok(admin.post(f"/api/permits/{pid}/fees", json=body), 201)


def test_the_fee_of_a_denied_permit_cannot_be_overridden(admin_client):
    pid = _priced_permit(admin_client)
    sql("UPDATE permits SET status = 'denied' WHERE id = %s", pid)
    res = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$80.00"})
    assert res.status_code == 409, res.text
    assert _permit(admin_client, pid)["fee_summary"]["fees_assessed_cents"] == 5000


def test_an_override_cannot_go_below_the_state_surcharge(admin_client):
    pid = _priced_permit(admin_client)
    _add_entry(admin_client, pid, "fee", 10, category="state_surcharge")
    res = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$5.00"})
    assert res.status_code == 400 and "at least $10.00" in res.json()["detail"], res.text


@pytest.mark.parametrize("over, words", [
    ({"amount_dollars": 0}, "greater than zero"), ({"description": "   "}, "Description is required"),
])
def test_a_ledger_entry_needs_an_amount_and_a_description(admin_client, over, words):
    pid = _priced_permit(admin_client)
    body = {"entry_type": "fee", "amount_dollars": 10, "description": "Entry", **over}
    res = admin_client.post(f"/api/permits/{pid}/fees", json=body)
    assert res.status_code == 400 and words in res.json()["detail"], res.text


def test_paying_a_permit_marks_its_fees_paid_and_no_other_entry(admin_client):
    pid = _priced_permit(admin_client)
    ok(admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$60.00"}))  # recorded as an adjustment
    permit = _add_entry(admin_client, pid, "payment", 60)
    assert {e["entry_type"]: e["status"] for e in permit["fee_entries"]} == {
        "fee": "paid", "adjustment": "unpaid", "payment": "paid"}


def test_a_permit_left_without_fees_owes_nothing_and_others_keep_theirs(admin_client):
    other, pid = _priced_permit(admin_client), _priced_permit(admin_client)
    [fee] = _permit(admin_client, pid)["fee_entries"]
    assert ok(admin_client.delete(f"/api/permits/{pid}/fees/{fee['id']}"))["fee_amount"] == "$0.00"
    assert _permit(admin_client, other)["fee_amount"] == "$50.00"
    # An entry that is not a fee, so there are entries again but still nothing assessed.
    assert _add_entry(admin_client, pid, "escrow_deposit", 10)["fee_amount"] == "$0.00"
    assert _permit(admin_client, other)["fee_amount"] == "$50.00"


def test_a_draft_is_not_taken_for_paid_because_another_permit_is(admin_client):
    from app.db import pool
    from app.modules.permits.fees import carry_draft_payment

    paid, unpaid = _priced_permit(admin_client), _priced_permit(admin_client)
    sql("UPDATE permits SET payment_status = 'paid' WHERE id = %s", paid)
    sql("DELETE FROM permit_fee_entries WHERE permit_id = %s", unpaid)
    sql("UPDATE permits SET fee_amount = '$100.00', payment_status = 'unpaid' WHERE id = %s", unpaid)
    with pool.connection() as conn, conn.transaction():
        assert carry_draft_payment(conn, unpaid, "admin", replaces_quote=False) is False
    assert sql("SELECT count(*) FROM permit_fee_entries WHERE permit_id = %s", unpaid) == (0,)
