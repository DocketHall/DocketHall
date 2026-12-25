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


def _entries(admin, pid, entry_type) -> list[dict]:
    return [e for e in _permit(admin, pid)["fee_entries"] if e["entry_type"] == entry_type]


def test_a_closed_permit_does_not_close_the_books_of_another(admin_client):
    closed = _priced_permit(admin_client)
    sql("UPDATE permits SET status = 'closed' WHERE id = %s", closed)
    _add_entry(admin_client, _priced_permit(admin_client), "fee", 10)


def test_a_fee_for_a_permit_that_does_not_exist_is_refused(admin_client):
    body = {"entry_type": "fee", "amount_dollars": 10, "description": "Entry"}
    assert admin_client.post("/api/permits/999999/fees", json=body).status_code == 404


@pytest.mark.parametrize("over, words", [
    ({"entry_type": "gift"}, "entry type"), ({"category": "bribe"}, "category"), ({"status": "maybe"}, "status"),
])
def test_an_unknown_kind_of_ledger_entry_is_refused(admin_client, over, words):
    body = {"entry_type": "fee", "amount_dollars": 10, "description": "Entry", **over}
    res = admin_client.post(f"/api/permits/{_priced_permit(admin_client)}/fees", json=body)
    assert res.status_code == 400 and words in res.json()["detail"], res.text


@pytest.mark.parametrize("change, words", [
    ({"category": "bribe"}, "category"), ({"status": "maybe"}, "status"),
    ({"amount_dollars": 0}, "greater than zero"), ({"amount_dollars": -5}, "greater than zero"),
])
def test_a_ledger_entry_cannot_be_changed_into_something_impossible(admin_client, change, words):
    pid = _priced_permit(admin_client)
    [fee] = _permit(admin_client, pid)["fee_entries"]
    res = admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json=change)
    assert res.status_code == 400 and words in res.json()["detail"], res.text
    assert _permit(admin_client, pid)["fee_entries"] == [fee]


def test_changing_one_ledger_entry_leaves_the_others(admin_client):
    pid = _priced_permit(admin_client)
    _add_entry(admin_client, pid, "fee", 60)
    first, second = _entries(admin_client, pid, "fee")
    ok(admin_client.patch(f"/api/permits/{pid}/fees/{first['id']}", json={"amount_dollars": 70, "category": "admin"}))
    after = {e["id"]: (e["amount_cents"], e["category"]) for e in _entries(admin_client, pid, "fee")}
    assert after == {first["id"]: (7000, "admin"), second["id"]: (second["amount_cents"], second["category"])}


def test_a_ledger_entry_is_reached_only_through_its_own_permit(admin_client):
    other, pid = _priced_permit(admin_client), _priced_permit(admin_client)
    _add_entry(admin_client, other, "payment", 10)
    [payment] = _entries(admin_client, other, "payment")
    [fee] = _entries(admin_client, other, "fee")
    for entry_id in (payment["id"], fee["id"], 999999):
        url = f"/api/permits/{pid}/fees/{entry_id}"
        assert admin_client.patch(url, json={"notes": "x"}).status_code == 404
        assert admin_client.delete(url).status_code == 404
    assert len(_permit(admin_client, other)["fee_entries"]) == 2
    assert "Ledger Entry Removed" not in [a["action"] for a in _permit(admin_client, pid)["activity_log"]]


def test_deleting_one_ledger_entry_leaves_the_others(admin_client):
    pid = _priced_permit(admin_client)
    _add_entry(admin_client, pid, "fee", 60)
    first, second = _entries(admin_client, pid, "fee")
    ok(admin_client.delete(f"/api/permits/{pid}/fees/{second['id']}"))
    assert [e["id"] for e in _permit(admin_client, pid)["fee_entries"]] == [first["id"]]


def test_a_fee_entered_as_paid_by_card_online_cannot_be_changed(admin_client):
    pid = _priced_permit(admin_client)
    _add_entry(admin_client, pid, "fee", 10, payment_method=" Stripe ")
    fee = next(e for e in _entries(admin_client, pid, "fee") if e["amount_cents"] == 1000)
    url = f"/api/permits/{pid}/fees/{fee['id']}"
    for res in (admin_client.patch(url, json={"notes": "x"}), admin_client.delete(url)):
        assert res.status_code == 409 and "Stripe" in res.json()["detail"], res.text


def test_all_that_was_received_can_be_refunded(admin_client):
    pid = _priced_permit(admin_client)
    _add_entry(admin_client, pid, "payment", 20)
    assert _add_entry(admin_client, pid, "refund", 20)["fee_summary"]["payments_cents"] == 0


def _mark_paid(admin, pid, entry) -> dict:
    return ok(admin.patch(f"/api/permits/{pid}/fees/{entry['id']}", json={"status": "paid"}))


def test_marking_a_fee_paid_records_only_the_payment_that_is_missing(admin_client):
    other, pid = _priced_permit(admin_client), _priced_permit(admin_client)
    _add_entry(admin_client, other, "payment", 500)
    _add_entry(admin_client, pid, "fee", 60)
    _add_entry(admin_client, pid, "payment", 10)
    first = _entries(admin_client, pid, "fee")[0]  # $50.00
    _mark_paid(admin_client, pid, first)
    payments = _entries(admin_client, pid, "payment")
    assert [p["amount_cents"] for p in payments] == [1000, 4000]
    assert payments[1]["description"] == f"Payment for {first['description']}"


def test_marking_a_fee_paid_that_payments_already_cover_records_none(admin_client):
    pid = _priced_permit(admin_client)
    _add_entry(admin_client, pid, "fee", 60)
    _add_entry(admin_client, pid, "payment", 50)
    _mark_paid(admin_client, pid, _entries(admin_client, pid, "fee")[0])
    assert [p["amount_cents"] for p in _entries(admin_client, pid, "payment")] == [5000]


def test_a_note_on_a_fee_marked_paid_long_ago_records_no_payment(admin_client):
    pid = _priced_permit(admin_client)
    sql("UPDATE permit_fee_entries SET status = 'paid' WHERE permit_id = %s", pid)
    [fee] = _entries(admin_client, pid, "fee")
    ok(admin_client.patch(f"/api/permits/{pid}/fees/{fee['id']}", json={"notes": "Receipt on file"}))
    assert _entries(admin_client, pid, "payment") == []


def test_marking_the_fee_paid_issues_a_permit_that_issues_on_payment(admin_client):
    tag = uuid.uuid4().hex[:8]
    kind = ok(admin_client.post("/api/permits/admin/types", json={
        "name": f"Instant {tag}", "pricing_mode": "fixed_instant", "base_fee_cents": 5000, "auto_issue_on_payment": True}), 201)
    use = ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": f"Instant use {tag}"}), 201)
    pid = ok(admin_client.post("/api/permits", json={
        "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Fee Tester",
        "property_address": f"{tag} Instant Way", "accepted_terms": True}), 201)["id"]
    [fee] = _entries(admin_client, pid, "fee")
    assert _mark_paid(admin_client, pid, fee)["status"] == "issued"


def _calculate(admin, pid) -> dict:
    return ok(admin.post(f"/api/permits/{pid}/fees/calculate", json={"valuation_dollars": 10000, "add_to_ledger": True}))


def test_a_new_calculation_keeps_the_money_of_the_fees_it_replaces(admin_client):
    other, pid = _priced_permit(admin_client), _priced_permit(admin_client)
    _add_entry(admin_client, other, "payment", 40)
    _add_entry(admin_client, pid, "payment", 20)
    sql("UPDATE permit_fee_entries SET status = 'paid' WHERE permit_id = %s", pid)  # marked paid, $20.00 of it on record
    _calculate(admin_client, pid)
    assert [p["amount_cents"] for p in _entries(admin_client, pid, "payment")] == [2000, 3000]


def test_a_new_calculation_records_no_payment_when_nothing_was_paid(admin_client):
    pid = _priced_permit(admin_client)
    _calculate(admin_client, pid)
    assert _entries(admin_client, pid, "payment") == []


def test_a_new_calculation_keeps_waived_fees_and_entries_that_are_not_fees(admin_client):
    pid = _priced_permit(admin_client)
    [base] = _entries(admin_client, pid, "fee")
    ok(admin_client.patch(f"/api/permits/{pid}/fees/{base['id']}", json={"status": "waived"}))
    _add_entry(admin_client, pid, "payment", 10, description="Calculated Permit Fee (paid at the counter)")
    _calculate(admin_client, pid)
    assert base["id"] in [e["id"] for e in _entries(admin_client, pid, "fee")]
    assert [p["amount_cents"] for p in _entries(admin_client, pid, "payment")] == [1000]


def test_a_first_calculation_does_not_say_that_fees_were_replaced(admin_client):
    tag = uuid.uuid4().hex[:8]
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": f"Quoted {tag}", "pricing_mode": "quote_required"}), 201)
    use = ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": f"Quoted use {tag}"}), 201)
    pid = ok(admin_client.post("/api/permits", json={
        "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Fee Tester",
        "property_address": f"{tag} Quote Way", "accepted_terms": True}), 201)["id"]
    assert "Fees Replaced" not in [a["action"] for a in _calculate(admin_client, pid)["activity_log"]]
