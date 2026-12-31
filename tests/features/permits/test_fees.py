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

"""Fees."""

from __future__ import annotations

import pytest

import sys
import unittest
from unittest.mock import MagicMock, patch

from tests.support.paths import REPO
from tests.support.payments import make_permit, ok, sql
from tests.support.rows import row
from tests.support.questions import agree

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self


@pytest.mark.usefixtures("sample_city")
def test_configurable_valuation_brackets(admin_client):
    cat_res = admin_client.get("/api/permits/admin/catalog")
    assert cat_res.status_code == 200
    catalog = cat_res.json()
    settings = catalog["settings"]
    assert isinstance(settings.get("valuation_brackets"), list)
    assert len(settings["valuation_brackets"]) >= 1

    use = catalog["uses"][0]
    created = admin_client.post("/api/permits", json={
        "permit_type_id": use["permit_type_id"],
        "permit_use_id": use["id"],
        "applicant_name": "Bracket Tester",
        "property_address": "100 Main St",
        "accepted_terms": True,
    })
    assert created.status_code == 201, created.text
    permit_id = created.json()["id"]

    # Reject multiple open-ended brackets
    bad = admin_client.put("/api/permits/admin/settings", json={
        **settings,
        "valuation_brackets": [
            {"max_valuation": None, "base_fee": 10, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False},
            {"max_valuation": None, "base_fee": 20, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False},
        ],
    })
    assert bad.status_code == 400

    # Configure MN Stat 326B.153 brackets
    mn_brackets = [
        {"max_valuation": 500, "base_fee": 29.50, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": True},
        {"max_valuation": 2000, "base_fee": 23.50, "excess_over": 500, "rate_per_unit": 3.05, "unit_size": 100, "round_up_fraction": True},
        {"max_valuation": 25000, "base_fee": 69.25, "excess_over": 2000, "rate_per_unit": 14.00, "unit_size": 1000, "round_up_fraction": True},
        {"max_valuation": None, "base_fee": 391.25, "excess_over": 25000, "rate_per_unit": 10.10, "unit_size": 1000, "round_up_fraction": True},
    ]
    saved = admin_client.put("/api/permits/admin/settings", json={
        **settings,
        "valuation_brackets": mn_brackets,
    })
    assert saved.status_code == 200, saved.text
    assert len(saved.json()["valuation_brackets"]) == 4

    # $1,250 -> $23.50 + ceil(750/100) * $3.05 = $23.50 + 8 * $3.05 = $47.90
    calc_1 = agree(admin_client, "POST", f"/api/permits/{permit_id}/fees/calculate", json={
        "valuation_dollars": 1250,
        "plan_review_pct": 0,
        "add_to_ledger": False,
    })
    assert calc_1.status_code == 200, calc_1.text
    assert calc_1.json()["base_fee_dollars"] == 47.90

    # $10,000 -> $69.25 + 8 * $14.00 = $181.25
    calc_2 = agree(admin_client, "POST", f"/api/permits/{permit_id}/fees/calculate", json={
        "valuation_dollars": 10000,
        "plan_review_pct": 0,
        "add_to_ledger": False,
    })
    assert calc_2.status_code == 200, calc_2.text
    assert calc_2.json()["base_fee_dollars"] == 181.25


class FeesTests(unittest.TestCase):
    def test_permit_ledger_and_renewals_behavioral(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.permits.fees import changes as fee_changes, ledger as fee_ledger
        from app.modules.permits.renewals import renewing as fr
        from fastapi import HTTPException

        # Terminal permit blocked
        class _TerminalPermitConn(_FakeConnBase):
            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = row(status="denied")
                return res

        with self.assertRaises(HTTPException) as ctx:
            fee_ledger.lock_mutable_permit(_TerminalPermitConn(), 12)
        self.assertEqual(ctx.exception.status_code, 409)

        # Stripe and paid payment entries immutable
        with self.assertRaises(HTTPException) as ctx:
            fee_changes._require_mutable_fee_entry("payment", "stripe", action="delete")
        self.assertEqual(ctx.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx:
            fee_changes._require_mutable_fee_entry("payment", "check", action="modify")
        self.assertEqual(ctx.exception.status_code, 409)

        # A recorded payment or refund is protected whatever its stored status
        for entry_type in ("payment", "refund"):
            with self.assertRaises(HTTPException) as ctx:
                fee_changes._require_mutable_fee_entry(entry_type, "check", action="delete")
            self.assertEqual(ctx.exception.status_code, 409)

        # Concurrent renewal does not send duplicate email when ON CONFLICT returns None
        class _RenewalRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = q if isinstance(q, str) else q.as_string(None)
                res = MagicMock()
                if "to_regclass" in qs:
                    res.fetchone.return_value = ("municipal_bills",)
                elif 'ON CONFLICT ("reference_number") DO NOTHING RETURNING id' in qs:
                    res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _RenewalRaceConn()
        email_mock = MagicMock()
        sample_item = {
            "category": "business_license",
            "category_label": "Business License / Permit",
            "source_id": 1,
            "reference": "LIC-1",
            "bill_reference": "REN-LIC-1-2026",
            "bill_type": "license",
            "entity_name": "Acme",
            "email": "acme@example.com",
            "address": "1 Main",
            "description": "Renewal",
            "fee_cents": 10000,
            "expires_at": "2026-12-31",
            "days_remaining": 10,
            "bill_exists": False,
        }
        with (
            patch.object(fr, "is_module_enabled", return_value=True),
            patch.object(fr, "is_demo_mode", return_value=False),
            patch.object(fr, "pool", fake_pool),
            patch.object(fr, "_collect_upcoming_renewals", return_value=[sample_item]),
            patch.object(fr, "send_direct_email", email_mock),
            patch.object(fr, "card_payments_on", return_value=False),
        ):
            res = fr.run_recurring_renewals(days_ahead=30, send_emails=True)
            self.assertEqual(res["created_bills"], 0)
            self.assertEqual(res["skipped_existing"], 1)
            self.assertEqual(res["emailed"], 0)
            email_mock.assert_not_called()


def _fee_lines(permit):
    return {e["description"]: e["amount_cents"] for e in permit["fee_entries"] if e["entry_type"] == "fee"}


def test_calculator_replaces_the_base_fee_and_earlier_calculations(admin_client):
    created = admin_client.post(
        "/api/permits/admin/types",
        json={"name": "Calculator Priced", "pricing_mode": "fixed_instant", "base_fee_cents": 5000},
    )
    assert created.status_code == 201, created.text
    type_id = created.json()["id"]
    use = admin_client.post("/api/permits/admin/uses", json={"permit_type_id": type_id, "name": "Deck"})
    assert use.status_code == 201, use.text
    permit = admin_client.post("/api/permits", json={
        "permit_type_id": type_id,
        "permit_use_id": use.json()["id"],
        "applicant_name": "Calculator Tester",
        "property_address": "100 Main St",
        "accepted_terms": True,
    }).json()
    pid = permit["id"]
    base_name = f"{permit['permit_type_name']} Base Fee"
    assert base_name in _fee_lines(permit)
    hand_entered = {"entry_type": "fee", "description": "Consultant review", "amount_dollars": 40}
    assert agree(admin_client, "POST", f"/api/permits/{pid}/fees", json=hand_entered).status_code == 201
    paid = {"entry_type": "payment", "description": "Check", "amount_dollars": permit["fee_entries"][0]["amount_cents"] / 100}
    assert agree(admin_client, "POST", f"/api/permits/{pid}/fees", json=paid).status_code == 201

    for valuation in (20000, 8000):
        res = agree(admin_client, "POST", f"/api/permits/{pid}/fees/calculate", json={
            "valuation_dollars": valuation, "plan_review_pct": 65, "add_to_ledger": True,
        })
        assert res.status_code == 200, res.text

    updated = res.json()
    lines = _fee_lines(updated)
    assert base_name not in lines
    assert lines["Consultant review"] == 4000
    calculated = [d for d in lines if d.startswith("Calculated Permit Fee")]
    assert calculated == ["Calculated Permit Fee (Valuation $8,000)"]
    assert len([d for d in lines if d.startswith("Plan Review Fee")]) == 1
    summary = updated["fee_summary"]
    assert summary["fees_assessed_cents"] == sum(lines.values())
    assert summary["balance_due_cents"] == sum(lines.values()) - round(paid["amount_dollars"] * 100)


def _ledger_permit(admin, applicant, *entries, **columns):
    """A permit quoted at $100.00 with these (type, cents, status, description, category) ledger entries."""
    permit = make_permit(admin, applicant)
    for kind, cents, *rest in entries:
        status, description, category = [*rest, *("unpaid", "Fee", "other")[len(rest):]]
        sql("INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, status, recorded_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'clerk')", permit["id"], kind, category, description, cents, status)
    for name, value in columns.items():
        sql(f"UPDATE permits SET {name} = %s WHERE id = %s", value, permit["id"])
    return permit


def _entries(permit):
    return sql("SELECT json_agg(json_build_array(entry_type, description, amount_cents, status) ORDER BY id) "
               "FROM permit_fee_entries WHERE permit_id = %s", permit["id"])[0] or []


def _totals(permit):
    return tuple(sql("SELECT fee_amount_cents, payment_status FROM permits WHERE id = %s", permit["id"]))


def _on_ledger(function, *args, **kwargs):
    from app.db import pool

    with pool.connection() as conn:
        return function(conn, *args, **kwargs)


def test_brackets_that_are_not_brackets_give_the_default_ones():
    from app.modules.permits.fees.totals import DEFAULT_VALUATION_BRACKETS, normalize_valuation_brackets

    assert normalize_valuation_brackets(["nonsense"]) == DEFAULT_VALUATION_BRACKETS


@pytest.mark.parametrize(("permit_status", "entry_status"), [("paid", "unpaid"), ("waived", "waived"), ("unpaid", "unpaid"), ("odd", "unpaid")])
def test_a_quoted_fee_keeps_whether_it_was_waived(permit_status, entry_status):
    from app.modules.permits.fees.totals import with_quoted_fee

    assert with_quoted_fee([], "$10.00", permit_status)[0]["status"] == entry_status


def test_money_on_one_permit_is_not_counted_for_another(admin_client, applicant_client):
    from app.modules.permits.fees.totals import permit_payment_received

    _ledger_permit(admin_client, applicant_client, ("payment", 10000, "paid"))
    mine = _ledger_permit(admin_client, applicant_client)
    assert not _on_ledger(permit_payment_received, mine["id"])


def test_replacing_a_quote_removes_only_that_permits_quoted_fee(admin_client, applicant_client):
    from app.modules.permits.fees.totals import QUOTED_FEE_DESCRIPTION as QUOTED
    from app.modules.permits.fees.totals import remove_quoted_fee_entry

    other = _ledger_permit(admin_client, applicant_client, ("fee", 500, "unpaid", QUOTED))
    mine = _ledger_permit(admin_client, applicant_client, ("fee", 700, "unpaid", QUOTED),
                          ("fee", 800, "unpaid", "Extra review"), ("payment", 100, "paid", QUOTED))
    _on_ledger(remove_quoted_fee_entry, mine["id"])
    assert _entries(mine) == [["fee", "Extra review", 800, "unpaid"], ["payment", QUOTED, 100, "paid"]]
    assert _entries(other) == [["fee", QUOTED, 500, "unpaid"]]


def test_a_quoted_fee_reaches_the_ledger_whatever_other_permits_hold(admin_client, applicant_client):
    from app.modules.permits.fees.totals import ensure_quoted_fee_entry

    _ledger_permit(admin_client, applicant_client, ("fee", 4000), ("payment", 4000, "paid"))
    mine = _ledger_permit(admin_client, applicant_client, payment_status="waived")
    assert _on_ledger(ensure_quoted_fee_entry, mine["id"], "clerk")
    assert [(kind, cents, status) for kind, _, cents, status in _entries(mine)] == [("fee", 10000, "waived")]


def test_changing_a_fee_looks_only_at_that_permits_ledger(admin_client, applicant_client):
    from app.modules.permits.fees.totals import override_assessed_fee

    _ledger_permit(admin_client, applicant_client, ("fee", 5000))
    mine = _ledger_permit(admin_client, applicant_client, ("fee", 10000))
    unlisted = _ledger_permit(admin_client, applicant_client)
    assert not _on_ledger(override_assessed_fee, unlisted["id"], "submitted", 12000, "clerk")
    assert _on_ledger(override_assessed_fee, mine["id"], "submitted", 12000, "clerk")
    assert [cents for _, _, cents, _ in _entries(mine)] == [10000, 2000]


def test_the_same_fee_again_changes_nothing_even_when_closed(admin_client, applicant_client):
    from app.modules.permits.fees.totals import override_assessed_fee

    permit = _ledger_permit(admin_client, applicant_client, ("fee", 10000))
    assert _on_ledger(override_assessed_fee, permit["id"], "closed", 10000, "clerk")
    assert len(_entries(permit)) == 1


def test_a_fee_may_be_lowered_to_exactly_the_surcharge(admin_client, applicant_client):
    from app.modules.permits.fees.totals import override_assessed_fee

    permit = _ledger_permit(admin_client, applicant_client, ("fee", 10000), ("fee", 500, "unpaid", "Surcharge", "state_surcharge"))
    assert _on_ledger(override_assessed_fee, permit["id"], "submitted", 500, "clerk")
    assert _totals(permit)[0] == 500


@pytest.mark.parametrize(("entries", "status"), [
    ([("payment", 500, "paid")], "unpaid"),
    ([("fee", 500), ("waiver", 500)], "waived"),
    ([("fee", 500), ("payment", 500, "paid")], "paid"),
])
def test_the_ledger_says_whether_a_permit_was_paid_or_waived(admin_client, applicant_client, entries, status):
    from app.modules.permits.fees.totals import sync_permit_fee_totals

    permit = _ledger_permit(admin_client, applicant_client, *entries)
    _on_ledger(sync_permit_fee_totals, permit["id"])
    assert _totals(permit)[1] == status


def test_paying_off_one_permit_marks_only_its_unpaid_fees(admin_client, applicant_client):
    from app.modules.permits.fees.totals import sync_permit_fee_totals

    other = _ledger_permit(admin_client, applicant_client, ("fee", 900))
    mine = _ledger_permit(admin_client, applicant_client, ("fee", 10000), ("fee", 2000, "waived"), ("payment", 10000, "paid"))
    _on_ledger(sync_permit_fee_totals, mine["id"])
    assert [status for *_, status in _entries(mine)] == ["paid", "waived", "paid"]
    assert _entries(other)[0][3] == "unpaid"
    assert _totals(mine) == (12000, "paid")
    assert _totals(other) == (10000, "unpaid")


def test_reopening_paid_fees_only_affects_unpaid_fee_lines_on_that_permit(admin_client, applicant_client):
    from app.modules.permits.fees.totals import reopen_paid_fees

    other = _ledger_permit(admin_client, applicant_client, ("fee", 5000, "paid"))
    mine = _ledger_permit(
        admin_client, applicant_client,
        ("fee", 5000, "paid"),
        ("payment", 5000, "paid"),
    )
    sql("UPDATE permit_fee_entries SET paid_at = now() WHERE status = 'paid'")
    _on_ledger(reopen_paid_fees, mine["id"])

    assert [status for *_, status in _entries(mine)] == ["unpaid", "paid"]
    assert _entries(other)[0][3] == "paid"
    assert sql(
        "SELECT paid_at IS NULL FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee'",
        mine["id"],
    ) == (True,)


def test_fee_entry_guards_cover_overpay_escrow_reopen_and_finished_permits(admin_client, applicant_client):
    from fastapi import HTTPException
    from app.modules.permits.fees.changes import _status_after_edit
    from app.modules.permits.fees.ledger import pay_fee_line
    from tests.support.questions import agree

    def _entry_ids(permit):
        return sql("SELECT COALESCE(array_agg(id ORDER BY id), '{}') FROM permit_fee_entries WHERE permit_id = %s", permit["id"])[0]

    # 1. _status_after_edit: raising a paid fee reopens it unless explicitly waived
    paid_fee = {"entry_type": "fee", "status": "paid", "amount_cents": 5000}
    assert _status_after_edit(paid_fee, 6000, None, False) == "unpaid"
    assert _status_after_edit(paid_fee, 6000, "paid", False) == "unpaid"
    assert _status_after_edit(paid_fee, 4000, None, False) is None

    # 2. pay_fee_line: refuses paying more than owed on the line
    permit = _ledger_permit(admin_client, applicant_client, ("fee", 5000, "unpaid"))
    fee_id = _entry_ids(permit)[0]
    with pytest.raises(HTTPException) as exc:
        _on_ledger(pay_fee_line, permit["id"], fee_id, 6000, method="check", reference="", username="admin")
    assert exc.value.status_code == 400

    # 3. Escrow refund exceeding deposit and deleting needed deposit are refused
    escrow_permit = _ledger_permit(admin_client, applicant_client, ("escrow_deposit", 10000, "paid"))
    dep_id = _entry_ids(escrow_permit)[0]
    url = f"/api/permits/{escrow_permit['id']}/fees"
    over_ref = agree(admin_client, "POST", url, json={"entry_type": "escrow_refund", "description": "Too much", "amount_dollars": 150})
    assert over_ref.status_code == 400
    ok_ref = agree(admin_client, "POST", url, json={"entry_type": "escrow_refund", "description": "Partial", "amount_dollars": 50})
    assert ok_ref.status_code == 201, ok_ref.text
    del_dep = agree(admin_client, "DELETE", f"{url}/{dep_id}")
    assert del_dep.status_code == 400

    # 4. Finished permit: amount change and reopening to unpaid are refused; waiving settles it
    closed = _ledger_permit(admin_client, applicant_client, ("fee", 4000, "unpaid"))
    closed_fee_id = _entry_ids(closed)[0]
    sql("UPDATE permits SET status = 'closed' WHERE id = %s", closed["id"])
    closed_url = f"/api/permits/{closed['id']}/fees/{closed_fee_id}"
    assert agree(admin_client, "PATCH", closed_url, json={"amount_dollars": 50}).status_code == 409
    assert agree(admin_client, "PATCH", closed_url, json={"status": "unpaid"}).status_code == 409
    assert agree(admin_client, "PATCH", closed_url, json={"status": "waived"}).status_code == 200

    # 5. Lowering a waiver reopens the paid fee it helped cover
    waived = _ledger_permit(admin_client, applicant_client, ("fee", 10000, "paid"), ("waiver", 10000, "waived"))
    fee_entry_id, waiver_id = _entry_ids(waived)
    lowered = agree(admin_client, "PATCH", f"/api/permits/{waived['id']}/fees/{waiver_id}", json={"amount_dollars": 50})
    assert lowered.status_code == 200, lowered.text
    assert sql("SELECT status FROM permit_fee_entries WHERE id = %s", fee_entry_id) == ("unpaid",)

    # 6. Marking a specific fee paid records that entry's own description in the audit log
    multi = _ledger_permit(
        admin_client, applicant_client,
        ("fee", 1000, "unpaid", "Earlier Fee"),
        ("fee", 2000, "unpaid", "Target Fee"),
    )
    target_fee_id = _entry_ids(multi)[1]
    marked = agree(
        admin_client, "PATCH", f"/api/permits/{multi['id']}/fees/{target_fee_id}",
        json={"status": "paid", "amount_paid_dollars": 20, "payment_method": "check"},
    )
    assert marked.status_code == 200, marked.text
    assert "Target Fee" in sql(
        "SELECT summary FROM core_audit_log WHERE action = 'permits.fee_updated' ORDER BY id DESC LIMIT 1"
    )[0]


def _patch_fee(admin, permit, number, **change):
    return agree(admin, "PATCH", f"/api/permits/{permit['id']}/fees/{number}", json=change)


def _numbers(permit):
    return sql("SELECT array_agg(id ORDER BY id) FROM permit_fee_entries WHERE permit_id = %s", permit["id"])[0]


def test_a_fee_is_marked_paid_by_its_own_permits_ledger_and_alone(admin_client, applicant_client):
    _ledger_permit(admin_client, applicant_client, ("fee", 1000, "paid"), ("payment", 90000, "paid"))
    mine = _ledger_permit(admin_client, applicant_client, ("fee", 5000, "unpaid", "First"), ("fee", 3000, "unpaid", "Second"))
    ok(_patch_fee(admin_client, mine, _numbers(mine)[0], status="paid", amount_paid_dollars=50, payment_method="check"))
    assert [(name, status) for kind, name, _, status in _entries(mine) if kind == "fee"] == [("First", "paid"), ("Second", "unpaid")]


def test_the_amount_paid_is_given_exactly_when_a_fee_is_marked_paid(admin_client, applicant_client):
    permit = _ledger_permit(admin_client, applicant_client, ("fee", 5000))
    [fee] = _numbers(permit)
    for change, words in (({"status": "paid"}, "Enter the amount paid"),
                          ({"notes": "Called", "amount_paid_dollars": 50}, "An amount paid is only for a fee being marked paid")):
        refused = _patch_fee(admin_client, permit, fee, **change)
        assert refused.status_code == 400 and words in refused.text
    assert _entries(permit) == [["fee", "Fee", 5000, "unpaid"]]


def test_escrow_is_released_only_from_the_permits_own_deposit(admin_client, applicant_client):
    _ledger_permit(admin_client, applicant_client, ("escrow_deposit", 50000, "paid"))
    mine = _ledger_permit(admin_client, applicant_client, ("escrow_deposit", 10000, "paid"))
    url = f"/api/permits/{mine['id']}/fees"
    release = {"entry_type": "escrow_refund", "description": "Release"}
    assert agree(admin_client, "POST", url, json={**release, "amount_dollars": 150}).status_code == 400
    ok(agree(admin_client, "POST", url, json={**release, "amount_dollars": 60}), 201)
    lowered = _patch_fee(admin_client, mine, _numbers(mine)[0], amount_dollars=50)
    assert lowered.status_code == 400 and "more than was deposited" in lowered.text


def test_a_fee_is_owed_again_once_the_waiver_that_covered_it_is_deleted(admin_client, applicant_client):
    permit = _ledger_permit(admin_client, applicant_client, ("fee", 10000, "paid"), ("waiver", 10000, "waived", "Waiver"))
    ok(agree(admin_client, "DELETE", f"/api/permits/{permit['id']}/fees/{_numbers(permit)[1]}"))
    assert _entries(permit) == [["fee", "Fee", 10000, "unpaid"]]


@pytest.mark.parametrize(("existing", "cents", "status", "waives"), [
    ({"entry_type": "waiver", "status": "waived"}, 1500, None, 500),
    ({"entry_type": "waiver", "status": "waived"}, None, None, 0),
    ({"entry_type": "fee", "status": "unpaid"}, None, "waived", 1000),
    ({"entry_type": "fee", "status": "waived"}, None, "waived", 0),
    ({"entry_type": "fee", "status": "unpaid"}, 1500, None, 0),
])
def test_what_a_change_waives_is_only_what_it_adds(existing, cents, status, waives):
    from app.modules.permits.fees.changes import _newly_waived

    assert _newly_waived({**existing, "amount_cents": 1000}, cents, status) == waives


def test_the_calculator_names_the_quoted_fee_that_it_would_replace(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("DELETE FROM permit_fee_entries WHERE permit_id = %s", permit["id"])
    asked = admin_client.post(f"/api/permits/{permit['id']}/fees/calculate", json={"valuation_dollars": 1000, "add_to_ledger": True})
    assert asked.status_code == 409 and "$100.00" in asked.json()["detail"]


@pytest.mark.parametrize(("status", "payment_status", "totals", "words"), [
    ("draft", "unpaid", {}, "Nothing is due before you apply"),
    ("draft", "unpaid", {"payments_cents": 500}, "Paid"),
    ("submitted", "unpaid", {}, "Nothing due"),
    ("submitted", "waived", {}, "Waived"),
    ("submitted", "unpaid", {"waivers_cents": 500}, "Waived"),
])
def test_how_a_permit_with_nothing_owed_says_so(status, payment_status, totals, words):
    from app.modules.permits.fees.totals import payment_text

    nothing = dict.fromkeys(("payments_cents", "escrow_deposited_cents", "balance_due_cents", "escrow_due_cents", "not_collected_cents",
                             "waivers_cents", "fees_assessed_cents"), 0)
    assert payment_text({"status": status, "payment_status": payment_status, "fee_amount_cents": 500}, {**nothing, **totals}) == words
