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

"""What the daily billing run may touch, and what happens to a bill that is paid as it is deleted."""

import pytest

from tests.support.payments import make_bill, ok, sql
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401
from tests.support.platform import while_changing
from tests.support.questions import agree


@pytest.fixture()
def daily_run(admin_client, monkeypatch):
    from app import payments

    monkeypatch.setattr("app.mail.send_direct_email", lambda *_a, **_k: True)
    ok(agree(admin_client, "PUT", "/api/payments/automation-settings", json={"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00"}))
    return payments.run_daily_late_fees_and_delinquency


def _overdue(admin, bill_type="citation"):
    return make_bill(admin, bill_type=bill_type, due_date="2020-01-01", payer_email="pat@example.com", send_email=True)["id"]


@pytest.mark.parametrize(("module", "bill_type"), [("utilities", "utility"), ("citations", "citation")])
def test_bills_of_a_module_that_is_off_get_no_late_fee(admin_client, daily_run, module, bill_type):
    bills = {kind: _overdue(admin_client, kind) for kind in ("utility", "citation")}
    sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = %s", module)
    daily_run()
    charged = {kind for kind, bill in bills.items() if sql("SELECT late_fee_applied FROM municipal_bills WHERE id = %s", bill)[0]}
    assert charged == {"utility", "citation"} - {bill_type}


@pytest.mark.parametrize(("off", "charged"), [(["licensing"], True), (["permits"], True), (["licensing", "permits"], False)])
def test_licenses_and_other_fees_get_late_fees_while_licensing_or_permits_is_on(admin_client, daily_run, off, charged):
    bills = [_overdue(admin_client, kind) for kind in ("license", "misc")]
    sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = ANY(%s)", off)
    daily_run()
    assert [sql("SELECT late_fee_applied FROM municipal_bills WHERE id = %s", bill)[0] for bill in bills] == [charged, charged]


def test_a_late_notice_keeps_what_else_is_known_about_the_bill(admin_client, daily_run):
    bill = _overdue(admin_client)
    sql("UPDATE municipal_bills SET statement_meta = '{\"cycle\": \"Q4\"}' WHERE id = %s", bill)
    daily_run()
    kept = sql("SELECT statement_meta FROM municipal_bills WHERE id = %s", bill)[0]
    assert kept.pop("last_delinquency_notice_date")
    assert kept == {"cycle": "Q4"}


def test_a_bill_paid_as_it_is_deleted_is_kept(admin_client):
    bill = make_bill(admin_client)["id"]
    paid = "UPDATE municipal_bills SET payment_status = 'paid', amount_paid_cents = 10000 WHERE id = %s", (bill,)
    assert while_changing(*paid, lambda: agree(admin_client, "DELETE", f"/api/payments/bills/{bill}").status_code) == [409]
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill)[0] == "paid"
