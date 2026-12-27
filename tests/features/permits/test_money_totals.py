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

"""What a permit's money totals say: paid, waived, owed, overpaid and not collected."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import pdf_text, set_status, sign_up
from tests.support.questions import agree

UNCOLLECTED = ["denied", "withdrawn", "revoked", "cancelled"]


def entry(client, permit, kind, dollars, **more):
    body = {"entry_type": kind, "description": kind, "amount_dollars": dollars, **more}
    return client.post(f"/api/permits/{permit['id']}/fees", json=body)


def seen(client, permit):
    return ok(client.get(f"/api/permits/{permit['id']}"))


def owed(client, permit):
    summary = seen(client, permit)["fee_summary"]
    return summary["balance_due_cents"], summary["not_collected_cents"]


@pytest.mark.parametrize("status", UNCOLLECTED)
def test_the_city_does_not_ask_for_what_an_ended_permit_left_unpaid(admin_client, applicant_client, status):
    permit = make_permit(admin_client, applicant_client)
    ok(entry(admin_client, permit, "payment", 40), 201)
    sql("UPDATE permits SET escrow_required_cents = 5000 WHERE id = %s", permit["id"])
    assert seen(admin_client, permit)["fee_summary"]["escrow_due_cents"] == 5000
    set_status(permit, status)
    for reader in (admin_client, applicant_client):
        assert owed(reader, permit) == (0, 6000)
        assert seen(reader, permit)["fee_summary"]["escrow_due_cents"] == 0
    mine = ok(applicant_client.get("/api/my-account/summary"))["permits"][0]["fee_summary"]
    assert mine["balance_due_cents"] == 0
    assert "NotCollected$60.00" in pdf_text(admin_client.get(f"/api/permits/{permit['id']}/receipt").content)


@pytest.mark.parametrize("status", ["issued", "closed", "expired"])
def test_other_permits_still_owe_their_balance(admin_client, applicant_client, status):
    permit = make_permit(admin_client, applicant_client)
    set_status(permit, status)
    assert owed(admin_client, permit) == (10000, 0)
    assert "NotCollected" not in pdf_text(admin_client.get(f"/api/permits/{permit['id']}/receipt").content)


@pytest.mark.parametrize(("paid", "text"), [(40, "Partlypaid,therestisnotcollected"), (0, "Notcollected")])
def test_the_application_paper_of_a_denied_permit_says_the_fee_is_not_collected(admin_client, applicant_client, paid, text):
    permit = make_permit(admin_client, applicant_client)
    if paid:
        ok(entry(admin_client, permit, "payment", paid), 201)
    set_status(permit, "denied")
    assert text in pdf_text(admin_client.get(f"/api/permits/{permit['id']}/pdf").content)


def test_money_for_a_denied_permit_is_recorded_up_to_what_was_unpaid(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    set_status(permit, "denied")
    assert entry(admin_client, permit, "payment", 100.01).status_code in (400, 409)
    ok(entry(admin_client, permit, "payment", 100), 201)
    assert owed(admin_client, permit) == (0, 0)


def test_a_denied_permit_owes_its_fee_again_when_it_is_closed_instead(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    set_status(permit, "denied")
    url = f"/api/permits/{permit['id']}"
    refused = admin_client.patch(url, json={"status": "closed"})
    assert refused.status_code == 409 and "A balance of $100.00 is unpaid." in refused.json()["detail"], refused.text
    ok(agree(admin_client, "PATCH", url, json={"status": "closed"}, reason="Written off"))
    assert owed(admin_client, permit) == (10000, 0)


def test_the_revenue_report_keeps_uncollected_fees_out_of_the_balance(admin_client, applicant_client):
    def revenue():
        found = ok(admin_client.get("/api/permits/reports/summary"))["revenue"]
        return found["balance_due_cents"], found["not_collected_cents"]

    before = revenue()
    permits = [make_permit(admin_client, applicant_client) for _ in range(2)]
    for permit in permits:
        ok(entry(admin_client, permit, "payment", 30), 201)
    set_status(permits[0], "withdrawn")
    after = revenue()
    assert (after[0] - before[0], after[1] - before[1]) == (7000, 7000)
    csv = admin_client.get("/api/permits/reports/summary.csv").text
    assert f"Not Collected ($),{after[1] / 100:.2f}" in csv


# ------------------------------------------------------------------ the paid flag


def stored(permit):
    return sql("SELECT payment_status FROM permits WHERE id = %s", permit["id"])[0]


def test_a_fee_typed_on_a_permit_marked_paid_is_owed(admin_client, applicant_client):
    permit, other = (make_permit(admin_client, applicant_client, fee="") for _ in range(2))
    sql("UPDATE permits SET payment_status = 'paid' WHERE id = ANY(%s)", [permit["id"], other["id"]])
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"fee_amount": "$60.00"}))
    assert (stored(permit), stored(other)) == ("unpaid", "paid")
    assert owed(admin_client, permit) == (6000, 0)


def test_a_typed_fee_leaves_a_waived_permit_waived(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="")
    sql("UPDATE permits SET payment_status = 'waived' WHERE id = %s", permit["id"])
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"fee_amount": "$60.00"}))
    assert stored(permit) == "waived"


def test_the_update_corrects_permits_marked_paid_with_a_balance(admin_client, applicant_client):
    from app.db import pool
    from app.modules.permits.migrations import MIGRATIONS

    unpaid, part_paid, paid, free, waived = (make_permit(admin_client, applicant_client) for _ in range(5))
    ok(entry(admin_client, part_paid, "payment", 40), 201)
    ok(entry(admin_client, paid, "payment", 100), 201)
    sql("UPDATE permits SET fee_amount = '' WHERE id = %s", free["id"])
    sql("UPDATE permits SET payment_status = 'paid' WHERE id = ANY(%s)", [p["id"] for p in (unpaid, part_paid, paid, free)])
    sql("UPDATE permits SET payment_status = 'waived' WHERE id = %s", waived["id"])
    (update,) = [m for m in MIGRATIONS if m.name == "paid_only_when_the_ledger_says_so"]
    with pool.connection() as conn:
        update.up(conn)
    assert [stored(p) for p in (unpaid, part_paid, paid, free, waived)] == ["unpaid", "unpaid", "paid", "paid", "waived"]
    assert update.repeat_on_restore


# ------------------------------------------------------------------ deleting


@pytest.mark.parametrize("kind", ["payment", "escrow_deposit"])
def test_a_permit_with_money_on_record_is_not_deleted(admin_client, applicant_client, kind):
    permit = make_permit(admin_client, applicant_client)
    ok(entry(admin_client, permit, kind, 100), 201)
    if kind == "payment":
        ok(entry(admin_client, permit, "refund", 100), 201)
    refused = agree(admin_client, "DELETE", f"/api/permits/{permit['id']}")
    assert refused.status_code == 409 and "Withdrawn or Closed" in refused.json()["detail"], refused.text
    assert seen(admin_client, permit)["fee_entries"]


def test_a_permit_without_money_is_deleted(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    ok(entry(admin_client, permit, "waiver", 100), 201)
    assert agree(admin_client, "DELETE", f"/api/permits/{permit['id']}").status_code in (200, 204)
    assert admin_client.get(f"/api/permits/{permit['id']}").status_code == 404


# ------------------------------------------------------------------ permits entered at the counter


def test_a_permit_entered_for_somebody_else_is_not_the_clerks_to_pay(admin_client, applicant_client, api_app):
    clerk = sign_up(api_app, "non_admin_staff", "permits.manage")
    entered = make_permit(admin_client, clerk, applicant_email="resident@example.com")
    unnamed = make_permit(admin_client, clerk)
    sql("UPDATE permits SET applicant_email = '' WHERE id = %s", unnamed["id"])
    own = make_permit(admin_client, clerk, applicant_email=f" {clerk.user['email'].upper()} ")
    for permit in (entered, own):
        ok(admin_client.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": "Final", "scheduled_date": "2099-03-05"}), 201)
    account = ok(clerk.get("/api/my-account/summary"))
    assert [p["id"] for p in account["permits"]] == [own["id"]]
    assert entered["permit_number"] not in str(account)

    name = clerk.user["username"]
    assert [seen(admin_client, p)["entered_by"] for p in (entered, unnamed, own)] == [name, name, ""]


def test_an_applicants_own_permit_stays_in_their_account(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, applicant_email="another@example.com")
    assert [p["id"] for p in ok(applicant_client.get("/api/my-account/summary"))["permits"]] == [permit["id"]]
    assert seen(admin_client, permit)["entered_by"] == ""
    assert not seen(applicant_client, permit)["entered_by"]


# ------------------------------------------------------------------ fee brackets


def bracket(limit):
    return {"max_valuation": limit, "base_fee": 10, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False}


@pytest.mark.parametrize(("limits", "said"), [
    ([5000, 500, None], "Bracket 2 must have a higher Max Valuation than bracket 1, which has a maximum of $5,000."),
    ([500, 5000, 5000], "Bracket 3 must have a higher Max Valuation than bracket 2, which has a maximum of $5,000."),
    ([None, 500], "Bracket 2 must have a higher Max Valuation than bracket 1, which has no maximum."),
    ([500, 5000, None], ""),
    ([500, 5000], ""),
])
def test_brackets_are_saved_only_in_order(admin_client, limits, said):
    url = "/api/permits/admin/settings"
    before = ok(admin_client.get("/api/permits/admin/catalog"))["settings"]
    res = admin_client.put(url, json={**before, "valuation_brackets": [bracket(limit) for limit in limits]})
    saved = [b["max_valuation"] for b in ok(admin_client.get("/api/permits/admin/catalog"))["settings"]["valuation_brackets"]]
    if said:
        assert res.status_code == 400 and said in res.json()["detail"], res.text
        assert saved == [b["max_valuation"] for b in before["valuation_brackets"]]
    else:
        assert res.status_code == 200 and saved == limits, res.text
