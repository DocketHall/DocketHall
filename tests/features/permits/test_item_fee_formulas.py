"""A permit item charged by a formula of its own, and what every screen is told that applying costs."""
import pytest

from app.modules.permits.fees.catalog_fees import fee_to_apply
from tests.features.permits.test_fees_by_project_value import URL, apply, application, brackets, choice, edit, fee_lines, seen  # noqa: F401
from tests.support.payments import ok, sql

FORMULA = "$50 + $8 per $1,000 of value"


def test_the_fee_is_worked_out_from_the_value(admin_client, applicant_client):
    chosen = choice(admin_client, use={"fee_formula": FORMULA}, pricing_mode="quote_required", state_surcharge_cents=0)
    asked = ok(applicant_client.get(f"{URL}/uses/{chosen['permit_use_id']}/price", params={"estimated_value": "15,000"}))
    assert asked == {"fee_text": "$170.00"}
    permit = apply(applicant_client, chosen, estimated_value="$15,000")
    assert fee_lines(permit) == [("Calculated Permit Fee ($50.00 + $8.00 per $1,000.00 of value, valuation $15,000)", 17000)]
    # A corrected value corrects the fee, as with the brackets.
    edit(admin_client, permit, estimated_value="$20,000")
    assert [cents for _, cents in fee_lines(seen(admin_client, permit))] == [21000]


def test_the_state_surcharge_follows_the_value(admin_client, applicant_client):
    chosen = choice(admin_client, use={"fee_formula": FORMULA}, pricing_mode="quote_required", state_surcharge_cents=100)
    assert ("State Building Permit Surcharge", 750) in fee_lines(apply(applicant_client, chosen, estimated_value="$15,000"))


def test_a_value_must_be_given_when_the_formula_uses_it(admin_client, applicant_client):
    chosen = choice(admin_client, use={"fee_formula": FORMULA}, pricing_mode="quote_required")
    res = applicant_client.post(URL, json=application(chosen, estimated_value=""))
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "estimated_value"]
    draft = apply(applicant_client, chosen, estimated_value="", save_as_draft=True)
    res = applicant_client.post(f"{URL}/{draft['id']}/submit")
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "estimated_value"]
    plain = choice(admin_client, use={"fee_formula": "$20 + $5"}, pricing_mode="quote_required", state_surcharge_cents=0)
    assert [cents for _, cents in fee_lines(apply(applicant_client, plain, estimated_value=""))] == [2500]


def test_the_formula_comes_before_the_other_amounts(admin_client, applicant_client):
    chosen = choice(admin_client, use={"fee_formula": FORMULA, "upfront_fee_cents": 100, "fee_amount": "$9"}, state_surcharge_cents=0)
    assert [cents for _, cents in fee_lines(apply(applicant_client, chosen, estimated_value="$1,000"))] == [5800]


def test_staff_work_out_a_fee_too_large_to_charge(admin_client, applicant_client):
    chosen = choice(admin_client, use={"fee_formula": "90% of value", "fee_amount": "$9"}, pricing_mode="quote_required")
    permit = apply(applicant_client, chosen, estimated_value="$900,000,000")
    assert fee_lines(permit) == [] and permit["fee_amount"] == ""


def test_a_formula_is_saved_tidied_changed_and_cleared(admin_client):
    use = choice(admin_client, use={"fee_formula": " 50 + 8 per 1000 of value "})["permit_use_id"]
    url = f"{URL}/admin/uses/{use}"
    stored = lambda: sql("SELECT fee_formula FROM permit_uses WHERE id = %s", use)[0]  # noqa: E731
    assert stored() == "$50.00 + $8.00 per $1,000.00 of value"
    for wrong in ("$5 per hour", "$5 +", "value × value"):
        res = admin_client.patch(url, json={"fee_formula": wrong})
        assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "fee_formula"], wrong
    ok(admin_client.patch(url, json={"name": "Deck"}))
    assert stored() == "$50.00 + $8.00 per $1,000.00 of value"
    assert ok(admin_client.patch(url, json={"fee_formula": "2% of value"}))["fee_formula"] == stored() != ""
    ok(admin_client.patch(url, json={"fee_formula": " "}))
    assert stored() == ""


KIND = {"pricing_mode": "base_plus_review", "base_fee_cents": 2950, "state_surcharge_cents": 100}
QUOTED = {**KIND, "pricing_mode": "quote_required"}
BY_VALUE = {**KIND, "pricing_mode": "valuation"}
ITEM = {"fee_formula": "", "fee_amount_cents": None, "fee_is_yearly": False, "fee_note": "", "upfront_fee_cents": None, "escrow_cents": 0}


@pytest.mark.parametrize(("kind", "item", "cents", "asks", "text"), [
    (KIND, {"upfront_fee_cents": 20000, "escrow_cents": 350000}, 20000, False,
     "$200.00 + $1.00 surcharge + $3,500.00 refundable escrow (review fees may be added)"),
    (KIND, {"upfront_fee_cents": 0}, 0, False, "No fee to apply"),
    (KIND, {"upfront_fee_cents": 0, "escrow_cents": 5000}, 0, False, "No fee to apply + $50.00 refundable escrow"),
    (KIND, {}, 2950, False, "$29.50 + $1.00 surcharge (review fees may be added)"),
    ({**KIND, "pricing_mode": "fixed_instant"}, {}, 2950, False, "$29.50 + $1.00 surcharge"),
    ({**KIND, "base_fee_cents": 0}, {}, None, False, "Assessed upon review"),
    (QUOTED, {"fee_note": "Based on size"}, None, False, "Based on size"),
    (QUOTED, {"fee_amount_cents": 7500}, None, False, "$75.00"),
    (QUOTED, {}, None, False, "Assessed upon review"),
    (QUOTED, {"escrow_cents": 5000}, None, False, "Assessed upon review + $50.00 refundable escrow"),
    (BY_VALUE, {}, None, True, "Worked out from your project value"),
    (BY_VALUE, {"fee_amount_cents": 7500}, None, False, "$75.00"),
    (BY_VALUE, {"upfront_fee_cents": 500}, 500, False, "$5.00 + $1.00 surcharge"),
    (QUOTED, {"fee_formula": "$50.00 + $8.00 per $1,000.00 of value", "escrow_cents": 5000}, None, True,
     "$50.00 + $8.00 per $1,000.00 of value + $50.00 refundable escrow"),
    (BY_VALUE, {"fee_formula": "$20.00 + $5.00"}, 2500, False, "$25.00 + $1.00 surcharge"),
    (None, {}, None, False, "Assessed upon review"),
])
def test_what_an_applicant_is_told(kind, item, cents, asks, text):
    assert fee_to_apply(kind, {**ITEM, **item}) == {"charged_cents": cents, "asks_value": asks, "apply_fee_text": text}


def test_the_public_catalog_says_what_applying_costs(admin_client, anon_client):
    chosen = choice(admin_client, use={"fee_formula": FORMULA}, pricing_mode="quote_required")
    [use] = [u for u in ok(anon_client.get(f"{URL}/public/catalog"))["uses"] if u["id"] == chosen["permit_use_id"]]
    assert (use["charged_cents"], use["asks_value"], use["apply_fee_text"]) == (None, True, "$50.00 + $8.00 per $1,000.00 of value")


def test_each_item_has_its_own_price(admin_client):
    from app.db import pool
    from app.modules.permits.applications.queries import use_to_resubmit

    ids = [choice(admin_client, use={"fee_formula": text})["permit_use_id"] for text in ("$20", FORMULA)]
    with pool.connection() as conn:
        assert [use_to_resubmit(conn, use)["fee_formula"] for use in ids] == ["$20.00", "$50.00 + $8.00 per $1,000.00 of value"]


def test_staff_set_the_fee_when_the_formula_comes_to_less_than_nothing(admin_client, applicant_client):
    chosen = choice(admin_client, use={"fee_formula": "$3,000,000 - $1 per $1 of value"}, pricing_mode="quote_required", state_surcharge_cents=0)
    applied = apply(applicant_client, chosen, estimated_value="$4,000,000")
    stored = sql("SELECT fee_amount_cents, payment_status, status FROM permits WHERE id = %s", applied["id"])
    assert stored[0] is None and stored[2] != "issued", stored
