"""Only money that is past due can be certified to property taxes."""

from datetime import timedelta

from tests.support.days import day
from tests.support.payments import account, make_account, make_bill, ok, sql, stored_bill
from tests.support.questions import agree

CERTIFY = "/api/utilities/tax-certification/certify"
ROLL = "/api/utilities/tax-certification?year=2030"
CERTIFIED_LINE = "Past-due balance certified to property taxes"


def _today() -> str:
    from app.values.civic_time import city_today
    from app.db import pool

    with pool.connection() as conn:
        return city_today(conn).isoformat()


def _statement(admin, made, due_date, *amounts):
    return ok(agree(admin, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": due_date,
        "line_items_override": [{"label": f"Charge {n}", "amount": amount} for n, amount in enumerate(amounts)],
    }), 201)


def _bill(bill_id):
    return stored_bill(bill_id)


def _listed(admin):
    return {i["account_number"]: i["utility_balance"] for i in ok(admin.get(ROLL))["items"]}


def test_a_bill_that_is_not_past_due_cannot_be_certified(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1")
    today = _statement(admin_client, made, _today(), "40")
    other = make_account(admin_client, parcel_id="PAR-2")
    undated = make_bill(admin_client, bill_type="utility", account_number=other["account_number"])
    assert _listed(admin_client) == {}
    assert ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))["certified_count"] == 0
    assert account(made["id"])["previous_balance"] == 40
    assert [_bill(b["id"])["payment_status"] for b in (today, undated)] == ["unpaid", "unpaid"]


def test_only_the_past_due_part_of_a_statement_is_certified(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1")
    old = _statement(admin_client, made, day(-60), "100")
    new = _statement(admin_client, made, day(30), "30", "20")
    ok(admin_client.post(f"/api/payments/bills/{new['id']}/record-payment", json={"payment_amount": "10"}))
    assert _listed(admin_client) == {made["account_number"]: 90}
    ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))
    assert account(made["id"])["previous_balance"] == 50
    assert _bill(old["id"])["payment_status"] == "rolled_over"
    bill = _bill(new["id"])
    status, amount, lines, meta = (bill[name] for name in ("payment_status", "amount_due_cents", "line_items", "statement_meta"))
    assert (status, amount) == ("partial", 6000)  # 50 of its own charges, after the 10 already paid
    assert lines[-1] == {"label": CERTIFIED_LINE, "amount": "-$90.00"}
    assert meta["after_due_date_amount"] == "$52.50"  # 50 still owed, plus the 5% late fee
    # A year later what is left has not become two debts: the roll lists what is still owed, once.
    # Two days, not one: the city's date can still be a day behind the server's.
    sql("UPDATE municipal_bills SET due_date = %s WHERE id = %s", day(-2), new["id"])
    ok(agree(admin_client, "POST", f"{CERTIFY}?year=2031"))
    assert account(made["id"])["previous_balance"] == 0
    assert _bill(new["id"])["payment_status"] == "certified_to_tax"


def test_a_statement_with_no_charges_of_its_own_is_closed_by_certification(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    carried = _statement(admin_client, made, day(30))
    assert _listed(admin_client) == {made["account_number"]: 80}
    ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))
    assert _bill(carried["id"])["payment_status"] == "certified_to_tax"
    assert account(made["id"])["previous_balance"] == 0


def test_a_credit_brought_forward_lowers_what_is_not_yet_due(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1", previous_balance=-30)
    _statement(admin_client, made, day(30), "50")
    sql("UPDATE utility_accounts SET previous_balance_cents = previous_balance_cents + 2500 WHERE id = %s", made["id"])
    assert _listed(admin_client) == {made["account_number"]: 25}


def test_a_bill_that_is_not_a_statement_counts_its_whole_amount(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1", previous_balance=15)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"], due_date=day(5))
    # Staff can no longer save lines that do not add up, but an older bill may hold them.
    sql("UPDATE municipal_bills SET line_items = %s::jsonb WHERE id = %s", '[{"label": "Part", "amount": "$1.00"}]', bill["id"])
    assert _listed(admin_client) == {made["account_number"]: 15}


def test_a_past_due_amount_at_the_city_minimum_is_not_certified(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"tax_cert_min_balance": 80}))
    make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    over = make_account(admin_client, parcel_id="PAR-2", previous_balance=80.01)
    assert _listed(admin_client) == {over["account_number"]: 80.01}


def test_certifying_one_account_changes_only_its_bills_and_not_one_due_today(admin_client):
    from app.values.civic_time import city_today
    from app.db import pool
    from app.payments.carried_debt import certify_open_statements

    mine = make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    theirs = make_account(admin_client, parcel_id="PAR-2", previous_balance=80)
    later = (city_today() + timedelta(days=30)).isoformat()
    carried, other = (_statement(admin_client, made, later, "20") for made in (mine, theirs))
    due_today = _statement(admin_client, make_account(admin_client, parcel_id="PAR-3"), city_today().isoformat(), "40")
    before = _bill(other["id"])
    with pool.connection() as conn, conn.transaction():
        for bill in (carried, due_today):
            certify_open_statements(conn, stored_bill(bill["id"])["utility_account_id"], city_today(), lambda cents: str(cents))
    assert _bill(carried["id"])["amount_due_cents"] == 2000  # what it brought forward went to the county
    assert _bill(other["id"]) == before
    assert _bill(due_today["id"])["payment_status"] == "unpaid"


def test_an_import_carries_over_what_that_account_owes(admin_client):
    from app.db import pool
    from app.modules.utilities.imports import _imported_previous_balance

    make_account(admin_client, "W-1", previous_balance=80)
    make_account(admin_client, "W-2", previous_balance=5)
    with pool.connection() as conn:
        assert _imported_previous_balance(conn, {}, "w-2") == (500, 500, "")
