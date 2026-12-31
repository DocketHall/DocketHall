"""A fee covered partly by a waiver or a lowered fee counts only the money actually paid."""
import uuid

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree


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
    return ok(agree(admin, "POST", f"/api/permits/{pid}/fees", json=body), 201)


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


def test_money_beyond_what_a_waiver_left_owed_is_overpaid(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "waiver", 60)
    assert _add(admin_client, pid, "payment", 55)["fee_summary"]["overpaid_cents"] == 1500


def test_a_lowered_fee_is_not_counted_as_received(admin_client):
    pid = _permit(admin_client)
    ok(admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$40.00"}))
    assert _totals(_add(admin_client, pid, "payment", 40)) == (4000, 0)


def test_a_refund_cannot_exceed_the_money_paid_on_a_partly_waived_fee(admin_client):
    pid, _ = _waived_then_paid(admin_client)
    res = agree(admin_client, "POST", f"/api/permits/{pid}/fees", json={"entry_type": "refund", "amount_dollars": 41, "description": "Back"})
    assert res.status_code == 400 and "$40.00" in res.json()["detail"], res.text
    assert _totals(_add(admin_client, pid, "refund", 40)) == (0, 4000)


def test_a_recalculation_records_no_payment_for_a_waived_amount(admin_client):
    pid, _ = _waived_then_paid(admin_client)
    permit = ok(agree(admin_client, "POST", f"/api/permits/{pid}/fees/calculate", json={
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
    assert fee["owed_cents"] == 4000
    permit = _mark(admin_client, pid, fee, 40)
    assert _payments(permit) == [4000]
    assert _totals(permit) == (4000, 0)


@pytest.mark.parametrize("change", ["remove", "shrink"])
def test_taking_back_a_waiver_leaves_the_rest_owed(admin_client, change):
    pid, permit = _waived_then_paid(admin_client)
    waiver = next(e for e in permit["fee_entries"] if e["entry_type"] == "waiver")
    url = f"/api/permits/{pid}/fees/{waiver['id']}"
    if change == "remove":
        permit, owed = ok(agree(admin_client, "DELETE", url)), 6000
    else:
        permit, owed = ok(agree(admin_client, "PATCH", url, json={"amount_dollars": 10})), 5000
    assert _totals(permit) == (4000, owed)
    assert permit["payment_status"] == "unpaid"


def test_raising_a_paid_fee_leaves_the_increase_owed(admin_client):
    pid = _permit(admin_client)
    permit = _add(admin_client, pid, "payment", 100)
    fee = next(e for e in permit["fee_entries"] if e["entry_type"] == "fee")
    permit = ok(agree(admin_client, "PATCH", f"/api/permits/{pid}/fees/{fee['id']}", json={"amount_dollars": 150}))
    assert _totals(permit) == (10000, 5000)


def _fees(permit) -> list[dict]:
    return [e for e in permit["fee_entries"] if e["entry_type"] == "fee"]


def _mark(admin, pid, fee, dollars, **over) -> dict:
    body = {"status": "paid", "amount_paid_dollars": dollars, **over}
    return ok(admin.patch(f"/api/permits/{pid}/fees/{fee['id']}", json=body))


def _get(admin, pid) -> dict:
    return ok(admin.get(f"/api/permits/{pid}"))


@pytest.mark.parametrize("amount", [None, 0, -1, 0.001])
def test_a_fee_is_not_marked_paid_without_the_amount_paid(admin_client, amount):
    pid = _permit(admin_client)
    [fee] = _fees(_get(admin_client, pid))
    body = {"status": "paid"} if amount is None else {"status": "paid", "amount_paid_dollars": amount}
    res = admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json=body)
    assert res.status_code == (400 if amount is None else 422), res.text
    assert ("Enter the amount paid" if amount is None else "amount") in res.text
    permit = _get(admin_client, pid)
    assert (_fees(permit)[0]["status"], permit["payment_status"], _payments(permit)) == ("unpaid", "unpaid", [])


def test_the_payment_carries_how_the_fee_was_paid(admin_client):
    pid = _permit(admin_client)
    [fee] = _fees(_get(admin_client, pid))
    permit = _mark(admin_client, pid, fee, 100, payment_method=" Check ", reference_number=" 1042 ")
    [payment] = [e for e in permit["fee_entries"] if e["entry_type"] == "payment"]
    assert (payment["payment_method"], payment["reference_number"], payment["paid_fee_id"]) == ("check", "1042", fee["id"])
    assert payment["description"] == f"Payment for {fee['description']}"
    assert (_fees(permit)[0]["status"], permit["payment_status"]) == ("paid", "paid")
    assert _fees(permit)[0]["paid_at"] and _fees(permit)[0]["owed_cents"] == 0


def test_a_smaller_amount_leaves_the_rest_of_that_fee_owing(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    first, second = _fees(_get(admin_client, pid))
    permit = _mark(admin_client, pid, first, 30)
    assert [(f["status"], f["owed_cents"]) for f in _fees(permit)] == [("unpaid", 7000), ("unpaid", 5000)]
    assert _totals(permit) == (3000, 12000)
    assert _payments(permit) == [3000]  # no payment was made up for the rest
    permit = _mark(admin_client, pid, first, 70)
    assert [(f["status"], f["owed_cents"]) for f in _fees(permit)] == [("paid", 0), ("unpaid", 5000)]
    assert permit["payment_status"] == "unpaid"
    assert _mark(admin_client, pid, second, 50)["payment_status"] == "paid"


def test_more_than_is_owed_on_a_fee_is_refused(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    first = _fees(_get(admin_client, pid))[0]
    res = admin_client.patch(f"/api/permits/{pid}/fees/{first['id']}", json={"status": "paid", "amount_paid_dollars": 100.01})
    assert res.status_code == 400 and "Only $100.00 is owed" in res.text, res.text
    assert _payments(_get(admin_client, pid)) == []


def test_a_fee_that_nothing_is_owed_on_cannot_be_paid(admin_client):
    pid = _permit(admin_client)
    permit = _add(admin_client, pid, "waiver", 100)
    [fee] = _fees(permit)
    assert fee["owed_cents"] == 0
    res = admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json={"status": "paid", "amount_paid_dollars": 1})
    assert res.status_code == 400 and "Nothing is owed" in res.text, res.text


def test_a_waived_fee_can_be_paid_after_all(admin_client):
    pid = _permit(admin_client)
    [fee] = _fees(_get(admin_client, pid))
    ok(agree(admin_client, "PATCH", f"/api/permits/{pid}/fees/{fee['id']}", json={"status": "waived"}))
    permit = _mark(admin_client, pid, fee, 100)
    assert (_fees(permit)[0]["status"], permit["fee_summary"]["waivers_cents"], _totals(permit)) == ("paid", 0, (10000, 0))


@pytest.mark.parametrize("change", [{"notes": "x"}, {"status": "waived"}, {"status": "unpaid"}])
def test_an_amount_paid_is_refused_when_no_fee_is_being_marked_paid(admin_client, change):
    pid = _permit(admin_client)
    [fee] = _fees(_get(admin_client, pid))
    res = agree(admin_client, "PATCH", f"/api/permits/{pid}/fees/{fee['id']}", json={**change, "amount_paid_dollars": 5})
    assert res.status_code == 400 and "only for a fee" in res.text, res.text


def _new_paid_fee(admin, pid, **over):
    body = {"entry_type": "fee", "amount_dollars": 50, "description": "Survey", "category": "engineer", "status": "paid", **over}
    return agree(admin, "POST", f"/api/permits/{pid}/fees", json=body)


def test_a_new_fee_entered_as_paid_needs_the_amount_paid(admin_client):
    pid = _permit(admin_client)
    res = _new_paid_fee(admin_client, pid)
    assert res.status_code == 400 and "Enter the amount paid" in res.text, res.text
    assert len(_fees(_get(admin_client, pid))) == 1


def test_a_new_fee_entered_as_paid_records_the_amount_given(admin_client):
    pid = _permit(admin_client)
    permit = ok(_new_paid_fee(admin_client, pid, amount_paid_dollars=20, payment_method="Cash"), 201)
    fee = _fees(permit)[1]
    [payment] = [e for e in permit["fee_entries"] if e["entry_type"] == "payment"]
    assert (fee["status"], fee["owed_cents"]) == ("unpaid", 3000)
    assert (payment["amount_cents"], payment["payment_method"], payment["category"], payment["paid_fee_id"]) == (
        2000, "cash", "engineer", fee["id"])
    permit = ok(_new_paid_fee(admin_client, pid, amount_paid_dollars=50), 201)
    assert _fees(permit)[2]["status"] == "paid"
    assert permit["fee_summary"]["payments_cents"] == 7000


@pytest.mark.parametrize("over", [{"status": "unpaid"}, {"entry_type": "payment"}])
def test_a_new_entry_that_is_not_a_paid_fee_takes_no_amount_paid(admin_client, over):
    res = _new_paid_fee(admin_client, _permit(admin_client), amount_paid_dollars=5, **over)
    assert res.status_code == 400 and "only for a fee" in res.text, res.text


def test_a_fee_paid_by_its_own_payment_stays_paid_when_a_waiver_is_taken_back(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    first, _ = _fees(_get(admin_client, pid))
    _mark(admin_client, pid, first, 100)
    permit = _add(admin_client, pid, "waiver", 50)
    assert [f["status"] for f in _fees(permit)] == ["paid", "paid"]
    waiver = next(e for e in permit["fee_entries"] if e["entry_type"] == "waiver")
    permit = ok(agree(admin_client, "DELETE", f"/api/permits/{pid}/fees/{waiver['id']}"))
    assert [f["status"] for f in _fees(permit)] == ["paid", "unpaid"]


def test_a_permit_cannot_be_set_to_paid_by_hand(admin_client):
    pid = _permit(admin_client)
    res = agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"payment_status": "paid", "review_notes": "x"})
    assert res.status_code == 400 and "recorded payments" in res.text, res.text
    permit = _get(admin_client, pid)
    assert (permit["payment_status"], permit["review_notes"], _payments(permit)) == ("unpaid", "", [])


def test_a_paid_permit_can_still_be_saved_and_its_fee_raised(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "payment", 100)
    saved = ok(agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"payment_status": "paid", "review_notes": "Fine"}))
    assert (saved["payment_status"], saved["review_notes"]) == ("paid", "Fine")
    raised = ok(agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"payment_status": "paid", "fee_amount": "$150.00"}))
    assert (raised["payment_status"], _totals(raised)) == ("unpaid", (10000, 5000))


def test_a_permit_can_still_be_set_to_waived(admin_client):
    pid = _permit(admin_client)
    assert ok(agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"payment_status": "waived"}))["payment_status"] == "waived"


def test_a_fee_line_marked_paid_is_not_money_by_itself(admin_client):
    pid = _permit(admin_client)
    sql("UPDATE permit_fee_entries SET status = 'paid', paid_at = now() WHERE permit_id = %s", pid)
    assert _totals(_get(admin_client, pid)) == (0, 10000)


def test_a_fee_alone_is_not_money_received_on_a_permit(admin_client):
    from app.db import pool
    from app.modules.permits.fees.totals import permit_payment_received

    pid = _permit(admin_client)
    with pool.connection() as conn:
        assert not permit_payment_received(conn, pid)


def test_a_paid_fee_is_unpaid_again_only_when_it_is_raised(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    first, _ = _fees(_get(admin_client, pid))
    _mark(admin_client, pid, first, 100)
    url = f"/api/permits/{pid}/fees/{first['id']}"
    for change in ({"notes": "x"}, {"amount_dollars": 100}, {"amount_dollars": 90}):
        assert _fees(ok(agree(admin_client, "PATCH", url, json=change)))[0]["status"] == "paid", change
    raised = ok(agree(admin_client, "PATCH", url, json={"amount_dollars": 130, "status": "paid"}))
    assert (_fees(raised)[0]["status"], _fees(raised)[0]["owed_cents"]) == ("unpaid", 3000)
    assert _payments(raised) == [10000]


def test_the_log_names_the_fee_that_was_paid(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    _, second = _fees(_get(admin_client, pid))
    log = _mark(admin_client, pid, second, 50)["activity_log"]
    assert [e["note"] for e in log if e["action"] == "Ledger Entry Updated"] == ["Fee ($50.00, paid)"]


def test_a_raised_waived_fee_stays_waived(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    first = _fees(_get(admin_client, pid))[0]
    url = f"/api/permits/{pid}/fees/{first['id']}"
    ok(agree(admin_client, "PATCH", url, json={"status": "waived"}))
    fee = _fees(ok(agree(admin_client, "PATCH", url, json={"amount_dollars": 130})))[0]
    assert (fee["status"], fee["owed_cents"]) == ("waived", 0)


def test_taking_back_a_waiver_leaves_waived_lines_and_other_permits_alone(admin_client):
    other = _permit(admin_client)
    _add(admin_client, other, "payment", 100)
    pid = _permit(admin_client)
    _add(admin_client, pid, "fee", 50)
    second = _fees(_get(admin_client, pid))[1]
    ok(agree(admin_client, "PATCH", f"/api/permits/{pid}/fees/{second['id']}", json={"status": "waived"}))
    _add(admin_client, pid, "payment", 40)
    permit = _add(admin_client, pid, "waiver", 60)
    waiver = next(e for e in permit["fee_entries"] if e["entry_type"] == "waiver")
    permit = ok(agree(admin_client, "DELETE", f"/api/permits/{pid}/fees/{waiver['id']}"))
    assert [f["status"] for f in _fees(permit)] == ["unpaid", "waived"]
    assert [e["status"] for e in permit["fee_entries"] if e["entry_type"] == "payment"] == ["paid"]
    assert _fees(_get(admin_client, other))[0]["status"] == "paid"


def test_what_another_permit_owes_does_not_count_on_this_one(admin_client):
    _permit(admin_client)
    pid = _permit(admin_client)
    [fee] = _fees(_add(admin_client, pid, "waiver", 100))
    res = admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json={"status": "paid", "amount_paid_dollars": 1})
    assert res.status_code == 400 and "Nothing is owed" in res.text, res.text


def test_a_waived_permit_is_not_marked_paid_on_the_state_report(admin_client):
    from app.values.civic_time import city_now

    pid = _permit(admin_client)
    _add(admin_client, pid, "waiver", 100)
    ok(admin_client.patch(f"/api/permits/{pid}", json={"status": "issued"}))
    number = _get(admin_client, pid)["permit_number"]
    rows = ok(admin_client.get(f"/api/permits/reports/doli?year={city_now().year}"))["rows"]
    [row] = [r for r in rows if r["permit_number"] == number]
    assert (row["paid"], row["is_paid"], row["paid_mark"]) == (0, False, "")


def test_a_payment_of_nothing_is_not_credited_to_a_permit(admin_client):
    from fastapi import HTTPException

    from app.db import pool
    from app.modules.permits.fees.online_payments import PERMIT_PAYMENTS

    pid = _permit(admin_client)
    with pytest.raises(HTTPException), pool.connection() as conn, conn.transaction():
        PERMIT_PAYMENTS.record_payment(conn, pid, "cs_test_nothing", 0)
    permit = _get(admin_client, pid)
    assert (permit["payment_status"], _payments(permit)) == ("unpaid", [])


def _waive(admin, pid, amount):
    return agree(admin, "POST", f"/api/permits/{pid}/fees", json={"entry_type": "waiver", "description": "Hardship", "amount_dollars": amount})


def test_no_more_is_waived_than_is_owed(admin_client):
    """$1,000 on a $55 balance was saved, and paid for the next fee too."""
    pid = _permit(admin_client)
    _add(admin_client, pid, "payment", 45)
    refused = _waive(admin_client, pid, "55.01")
    assert refused.status_code == 400
    assert refused.json()["detail"][0] == {**refused.json()["detail"][0], "msg": "Only $55.00 is owed, so no more than that can be waived"}
    assert _waive(admin_client, pid, "50").status_code == 201
    waiver = next(e for e in _get(admin_client, pid)["fee_entries"] if e["entry_type"] == "waiver")
    url = f"/api/permits/{pid}/fees/{waiver['id']}"
    assert agree(admin_client, "PATCH", url, json={"amount_dollars": "55.01"}).status_code == 400
    assert agree(admin_client, "PATCH", url, json={"amount_dollars": "55"}).status_code == 200
    assert agree(admin_client, "PATCH", url, json={"amount_dollars": "20"}).status_code == 200
    assert _get(admin_client, pid)["fee_summary"]["balance_due_cents"] == 3500


def test_a_fee_paid_in_part_is_not_waived_whole(admin_client):
    pid = _permit(admin_client)
    [fee] = _fees(_get(admin_client, pid))
    url = f"/api/permits/{pid}/fees/{fee['id']}"
    _add(admin_client, pid, "payment", 45)
    assert agree(admin_client, "PATCH", url, json={"status": "waived"}).status_code == 400
    assert _fees(_get(admin_client, pid))[0]["status"] == "unpaid"


def test_a_fee_left_on_a_denied_permit_can_still_be_waived(admin_client):
    pid = _permit(admin_client)
    sql("UPDATE permits SET status = 'denied' WHERE id = %s", pid)
    assert _waive(admin_client, pid, "100.01").status_code == 400
    assert _waive(admin_client, pid, "100").status_code == 201
