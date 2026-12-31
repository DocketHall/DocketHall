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


"""A permit type priced by project value bills on applying what the staff calculator would."""

import json
from pathlib import Path

import pytest

from app.modules.permits.models import validate_estimate
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree

URL = "/api/permits"
VALUES = json.loads((Path(__file__).parents[2] / "fixtures/project_values.json").read_text())
# $69.25 for the first $2,000, then $14 for each further $1,000: $153.25 for $8,000.
BRACKETS = [{"max_valuation": None, "base_fee": 69.25, "excess_over": 2000, "rate_per_unit": 14, "unit_size": 1000, "round_up_fraction": True}]
BY_VALUE_TEXT = "Valuation-based: see the fee schedule"


@pytest.fixture(autouse=True)
def brackets(api_app):  # the app opens the database pool, which a test of a plain function would not
    sql("INSERT INTO permit_portal_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    sql("UPDATE permit_portal_settings SET valuation_brackets = %s::jsonb WHERE id = 1", json.dumps(BRACKETS))


def choice(admin, *, use=None, **kind):
    tag = uid()
    kind = ok(admin.post(f"{URL}/admin/types", json={
        "name": f"Type {tag}", "pricing_mode": "valuation", "base_fee_cents": 2950, "state_surcharge_cents": 100, **kind}), 201)
    use = ok(admin.post(f"{URL}/admin/uses", json={
        "permit_type_id": kind["id"], "name": f"Use {tag}", "fee_note": BY_VALUE_TEXT, "requires_plans": True, **(use or {})}), 201)
    return {"permit_type_id": kind["id"], "permit_use_id": use["id"]}


def application(chosen, **over):
    return {**chosen, "applicant_name": "Alex Applicant", "property_address": "1 Main St", "accepted_terms": True,
            "estimated_value": "$8,000", **over}


def apply(client, chosen, **over):
    return ok(client.post(URL, json=application(chosen, **over)), 201)


def fee_lines(permit):
    return sorted((e["description"], e["amount_cents"]) for e in permit["fee_entries"] if e["entry_type"] == "fee")


def seen(admin, permit):
    return ok(admin.get(f"{URL}/{permit['id']}"))


def edit(admin, permit, **body):
    return ok(admin.patch(f"{URL}/{permit['id']}", json=body))


BILL = [("Calculated Permit Fee (Valuation $8,000)", 15325), ("Plan Review Fee (65%)", 9961), ("State Building Permit Surcharge", 400)]


def test_the_bill_is_the_calculators(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    assert fee_lines(permit) == BILL
    assert "Fees Replaced" not in [a["action"] for a in seen(admin_client, permit)["activity_log"]]
    assert (permit["fee_amount"], permit["payment_status"], permit["fee_summary"]["balance_due_cents"]) == ("$256.86", "unpaid", 25686)
    quote = ok(agree(admin_client, "POST", f"{URL}/{permit['id']}/fees/calculate", json={"valuation_dollars": 8000}))
    assert (quote["base_fee_dollars"], quote["plan_review_fee_dollars"]) == (153.25, 99.61)
    again = ok(agree(admin_client, "POST", f"{URL}/{permit['id']}/fees/calculate", json={"valuation_dollars": 8000, "add_to_ledger": True}))
    assert fee_lines(again) == BILL


def test_work_that_needs_no_plans_pays_no_plan_review(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client, use={"requires_plans": False}))
    assert fee_lines(permit) == [("Calculated Permit Fee (Valuation $8,000)", 15325), ("State Building Permit Surcharge", 400)]


def test_a_type_with_no_surcharge_adds_none(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client, state_surcharge_cents=0))
    assert fee_lines(permit) == BILL[:2]


def test_each_application_is_billed_for_its_own_value(admin_client, applicant_client):
    chosen = choice(admin_client)
    apply(applicant_client, chosen, estimated_value="$3,000")
    assert fee_lines(apply(applicant_client, chosen, property_address="2 Main St")) == BILL


def test_recalculating_keeps_what_the_calculator_did_not_charge(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    url = f"{URL}/{permit['id']}/fees"
    review = next(e for e in permit["fee_entries"] if e["description"].startswith("Plan Review"))
    ok(agree(admin_client, "PATCH", f"{url}/{review['id']}", json={"status": "waived"}))
    ok(admin_client.post(url, json={"entry_type": "fee", "description": "Records fee", "amount_dollars": 5}), 201)
    ok(agree(admin_client, "POST", url, json={"entry_type": "waiver", "description": "Plan Review Fee (goodwill)", "amount_dollars": 1}), 201)
    again = ok(agree(admin_client, "POST", f"{url}/calculate", json={"valuation_dollars": 8000, "plan_review_pct": 0, "add_to_ledger": True}))
    assert sorted(e["description"] for e in again["fee_entries"]) == [
        "Calculated Permit Fee (Valuation $8,000)", "Plan Review Fee (65%)", "Plan Review Fee (goodwill)",
        "Records fee", "State Building Permit Surcharge"]


def test_a_resubmitted_application_still_needs_its_value(admin_client, applicant_client):
    choice(admin_client, pricing_mode="quote_required")  # another type, which asks for no value
    permit = apply(applicant_client, choice(admin_client))
    sql("UPDATE permits SET status = 'needs_info', estimated_value_cents = NULL WHERE id = %s", permit["id"])
    res = applicant_client.post(f"{URL}/{permit['id']}/resubmit")
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "estimated_value"], res.text


def test_a_draft_is_billed_when_it_is_sent(admin_client, applicant_client):
    draft = apply(applicant_client, choice(admin_client), save_as_draft=True)
    assert draft["fee_entries"] == []
    assert fee_lines(ok(applicant_client.post(f"{URL}/{draft['id']}/submit"))) == BILL


@pytest.mark.parametrize(("use", "fee", "billed"), [
    ({"upfront_fee_cents": 500}, "$6.00", 600),
    ({"upfront_fee_cents": 0}, "$0.00", 0),
    ({"fee_amount": "$40.00"}, "$40.00", 0),
])
def test_a_use_with_its_own_amount_is_not_priced_by_value(admin_client, applicant_client, use, fee, billed):
    permit = apply(applicant_client, choice(admin_client, use=use))
    assert not any(d.startswith("Calculated") for d, _ in fee_lines(permit))
    assert (permit["fee_amount"], sum(c for _, c in fee_lines(permit))) == (fee, billed)


def test_only_this_pricing_mode_prices_by_value(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client, pricing_mode="quote_required"))
    assert (permit["fee_entries"], permit["fee_amount"]) == ([], "")


def test_the_value_is_required(admin_client, applicant_client):
    res = applicant_client.post(URL, json=application(choice(admin_client), estimated_value=""))
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "estimated_value"], res.text


def test_a_draft_needs_a_value_and_one_of_nothing_is_left_for_staff_to_quote(admin_client, applicant_client):
    draft = apply(applicant_client, choice(admin_client), save_as_draft=True)
    sql("UPDATE permits SET estimated_value_cents = NULL WHERE id = %s", draft["id"])
    res = applicant_client.post(f"{URL}/{draft['id']}/submit")
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "estimated_value"], res.text
    sql("UPDATE permits SET estimated_value_cents = 0 WHERE id = %s", draft["id"])
    permit = ok(applicant_client.post(f"{URL}/{draft['id']}/submit"))
    assert (permit["fee_entries"], permit["fee_amount"]) == ([], "")


@pytest.mark.parametrize("case", VALUES, ids=lambda c: c["text"] or "empty")
def test_the_values_the_form_accepts(case):
    """The web form reads the same cases."""
    if case["ok"]:
        assert validate_estimate(case["text"]) == case["text"].strip()
    else:
        with pytest.raises(ValueError):
            validate_estimate(case["text"])


@pytest.mark.parametrize("status", ["submitted", "under_review", "needs_info"])
def test_correcting_the_value_bills_it_again(admin_client, applicant_client, status):
    chosen = choice(admin_client)
    other = apply(applicant_client, chosen, property_address="2 Main St")
    permit = apply(applicant_client, chosen)
    sql("UPDATE permits SET status = %s WHERE id = %s", status, permit["id"])
    changed = edit(admin_client, permit, estimated_value="$3,000")
    assert fee_lines(changed) == [
        ("Calculated Permit Fee (Valuation $3,000)", 8325), ("Plan Review Fee (65%)", 5411), ("State Building Permit Surcharge", 150)]
    assert changed["fee_amount"] == "$138.86"
    assert fee_lines(seen(admin_client, other)) == BILL
    assert "Surcharge Kept" not in [a["action"] for a in seen(admin_client, changed)["activity_log"]]


def test_the_applicants_own_correction_bills_it_again(admin_client, applicant_client):
    chosen = choice(admin_client)
    other = apply(applicant_client, chosen, property_address="2 Main St")
    ok(agree(admin_client, "POST", f"{URL}/{other['id']}/fees/calculate", json={"valuation_dollars": 20000, "add_to_ledger": True}))
    permit = apply(applicant_client, chosen)
    # A non-fee entry with a calculated name recorded by staff does not keep the applicant from re-billing.
    ok(admin_client.post(f"{URL}/{permit['id']}/fees", json={
        "entry_type": "escrow_deposit", "description": "Calculated Permit Fee (deposit)", "amount_dollars": 1}), 201)
    sql("UPDATE permits SET status = 'needs_info' WHERE id = %s", permit["id"])
    changed = ok(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"estimated_value": "$3,000"}))
    assert changed["fee_amount"] == "$138.86"


def test_the_applicants_correction_keeps_a_fee_staff_worked_out(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    ok(agree(admin_client, "POST", f"{URL}/{permit['id']}/fees/calculate", json={
        "valuation_dollars": 20000, "plan_review_pct": 25, "add_to_ledger": True}))
    worked_out = fee_lines(seen(admin_client, permit))
    assert ("Calculated Permit Fee (Valuation $20,000)", 32125) in worked_out
    sql("UPDATE permits SET status = 'needs_info' WHERE id = %s", permit["id"])
    changed = ok(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"estimated_value": "$3,000"}))
    after = seen(admin_client, changed)
    assert fee_lines(after) == worked_out
    assert "Fee Kept" in [a["action"] for a in after["activity_log"]]


def test_staff_correcting_the_value_works_out_their_own_fee_again(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    ok(agree(admin_client, "POST", f"{URL}/{permit['id']}/fees/calculate", json={"valuation_dollars": 20000, "add_to_ledger": True}))
    changed = edit(admin_client, permit, estimated_value="$3,000")
    assert dict(fee_lines(changed))["Calculated Permit Fee (Valuation $3,000)"] == 8325


def test_a_paid_surcharge_stays_paid_when_the_value_is_corrected(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    sql("UPDATE permit_fee_entries SET status = 'paid', paid_at = now() WHERE permit_id = %s AND description = %s",
        permit["id"], "State Building Permit Surcharge")
    sql("UPDATE permits SET status = 'needs_info' WHERE id = %s", permit["id"])
    ok(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"estimated_value": "$3,000"}))
    lines = {e["description"]: e for e in seen(admin_client, permit)["fee_entries"] if e["entry_type"] == "fee"}
    assert lines["Calculated Permit Fee (Valuation $3,000)"]["amount_cents"] == 8325
    surcharge = lines["State Building Permit Surcharge"]
    assert (surcharge["amount_cents"], surcharge["status"]) == (400, "paid") and surcharge["paid_at"]
    (kept,) = [a for a in seen(admin_client, permit)["activity_log"] if a["action"] == "Surcharge Kept"]
    assert "would be $1.50" in kept["note"]


def test_a_paid_surcharge_that_stays_the_same_amount_is_not_flagged_kept(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client, state_surcharge_cents=400))
    sql("UPDATE permit_fee_entries SET status = 'paid', paid_at = now() WHERE permit_id = %s AND description = %s",
        permit["id"], "State Building Permit Surcharge")
    sql("UPDATE permits SET status = 'needs_info' WHERE id = %s", permit["id"])
    changed = ok(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"estimated_value": "$3,000"}))
    assert "Surcharge Kept" not in [a["action"] for a in seen(admin_client, changed)["activity_log"]]


def test_saving_the_same_value_changes_no_fee(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    edit(admin_client, permit, estimated_value="$8,000", applicant_name="Sam")
    sql("UPDATE permits SET status = 'needs_info' WHERE id = %s", permit["id"])
    changed = ok(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"estimated_value": " $8,000 "}))
    assert "Fees Replaced" not in [a["action"] for a in seen(admin_client, changed)["activity_log"]]


def _approved(admin, permit):
    sql("UPDATE permits SET status = 'approved' WHERE id = %s", permit["id"])


def _adjusted(admin, permit):
    edit(admin, permit, fee_amount="$100.00")


def _waiver(admin, permit):
    ok(agree(admin, "POST", f"{URL}/{permit['id']}/fees", json={"entry_type": "waiver", "description": "Hardship", "amount_dollars": 10}), 201)


def _waived_line(admin, permit):
    line = next(e for e in seen(admin, permit)["fee_entries"] if e["description"].startswith("Plan Review"))
    ok(agree(admin, "PATCH", f"{URL}/{permit['id']}/fees/{line['id']}", json={"status": "waived"}))


def _no_longer_by_value(admin, permit):
    sql("UPDATE permit_types SET pricing_mode = 'quote_required' WHERE id = %s", permit["permit_type_id"])


def _never_calculated(admin, permit):
    sql("DELETE FROM permit_fee_entries WHERE permit_id = %s AND description LIKE 'Calculated%%'", permit["id"])
    # A deposit is not a fee, whatever it is called.
    ok(admin.post(f"{URL}/{permit['id']}/fees", json={
        "entry_type": "escrow_deposit", "description": "Calculated Permit Fee (deposit)", "amount_dollars": 1}), 201)


@pytest.mark.parametrize("settled", [_approved, _adjusted, _waiver, _waived_line, _no_longer_by_value, _never_calculated])
def test_a_settled_fee_is_not_worked_out_again(admin_client, applicant_client, settled):
    chosen = choice(admin_client, use={"requires_plans": True})
    permit = apply(applicant_client, chosen)
    other = apply(applicant_client, chosen, property_address="2 Main St")
    settled(admin_client, permit)
    before = fee_lines(seen(admin_client, permit))
    assert fee_lines(edit(admin_client, permit, estimated_value="$3,000")) == before
    assert fee_lines(seen(admin_client, other)) == BILL


@pytest.mark.parametrize(("value", "least", "rate", "cents"), [
    ("$12,000", 100, 0.0005, 600),
    ("$1,000", 100, 0.0005, 100),  # the type's amount is the least
    ("$3,001", 100, 0.0005, 150),
    ("$3,010", 100, 0.0005, 151),
    ("$12,000", 100, 0, 100),
    ("$12,000", 100, 0.001, 1200),
])
def test_the_surcharge_follows_the_value(admin_client, applicant_client, value, least, rate, cents):
    ok(admin_client.put("/api/permits/reports/doli/config", json={"surcharge_rate": rate}))
    permit = apply(applicant_client, choice(admin_client, state_surcharge_cents=least), estimated_value=value)
    assert dict(fee_lines(permit))["State Building Permit Surcharge"] == cents


def test_an_application_whose_value_is_taken_away_keeps_its_fee(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    assert fee_lines(edit(admin_client, permit, estimated_value="")) == BILL


def test_a_corrected_value_leaves_other_surcharges_alone(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    sql("INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, status) "
        "VALUES (%s, 'fee', 'state_surcharge', 'Plumbing surcharge', 100, 'unpaid')", permit["id"])
    changed = dict(fee_lines(edit(admin_client, permit, estimated_value="$3,000")))
    assert (changed["Plumbing surcharge"], changed["State Building Permit Surcharge"]) == (100, 150)


def test_a_corrected_value_changes_only_the_surcharge_itself(admin_client, applicant_client):
    permit = apply(applicant_client, choice(admin_client))
    name = "State Building Permit Surcharge"
    for kind, category, status in (
        ("fee", "other", "unpaid"),
        ("payment", "state_surcharge", "paid"),
        ("escrow_deposit", "state_surcharge", "unpaid"),
    ):
        sql("INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, status) "
            "VALUES (%s, %s, %s, %s, 100, %s)", permit["id"], kind, category, name, status)
    edit(admin_client, permit, estimated_value="$3,000")
    lines = sql("SELECT array_agg(entry_type || ' ' || category || ' ' || amount_cents ORDER BY id) FROM permit_fee_entries "
                "WHERE permit_id = %s AND description = %s", permit["id"], name)[0]
    assert lines == ["fee state_surcharge 150", "fee other 100", "payment state_surcharge 100", "escrow_deposit state_surcharge 100"]


@pytest.mark.parametrize(("value", "more", "shown"), [
    ("$8,000", {}, "{total}"), ("$8,000", {"escrow_cents": 50000}, "{total} + $500.00 refundable escrow"),
    ("", {}, ""), ("a lot", {}, ""), ("$8,000", {"fee_amount": "$40"}, ""),
])
def test_the_form_shows_what_will_be_billed(admin_client, applicant_client, value, more, shown):
    choice(admin_client)
    chosen = choice(admin_client, use=more)
    url = f"{URL}/uses/{chosen['permit_use_id']}/price"
    text = ok(applicant_client.get(url, params={"estimated_value": value}))["fee_text"]
    billed = apply(applicant_client, chosen, estimated_value="$8,000")["fee_amount"]
    assert text == shown.format(total=billed)


def test_an_item_that_is_gone_has_no_price(applicant_client, anon_client):
    assert applicant_client.get(f"{URL}/uses/999999/price?estimated_value=5").status_code == 404
    assert anon_client.get(f"{URL}/uses/999999/price?estimated_value=5").status_code == 401


@pytest.mark.parametrize("off", ["permit_types", "permit_uses"])
def test_an_item_that_is_not_offered_has_a_price_for_staff_only(admin_client, applicant_client, off):
    chosen = choice(admin_client)
    url = f"{URL}/uses/{chosen['permit_use_id']}/price?estimated_value=8000"
    priced = ok(applicant_client.get(url))
    sql(f"UPDATE {off} SET is_active = FALSE WHERE id = %s", chosen["permit_type_id" if off == "permit_types" else "permit_use_id"])
    assert applicant_client.get(url).status_code == 404
    assert ok(admin_client.get(url)) == priced and priced["fee_text"]
