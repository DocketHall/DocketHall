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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""What staff see before they bill or mail anything."""

import pytest

from tests.support.payments import import_batch, ok, sql
from tests.support.questions import question as asked

RATES = {"water_unit_divisor": 1000, "water_rate_per_unit": 5, "water_min_charge": 0, "sewer_unit_divisor": 1000,
         "sewer_rate_per_unit": 2, "sewer_min_charge": 0, "water_tiers": [], "fixed_charges": []}


def _preview(admin, **usage):
    return ok(admin.post("/api/utilities/calculate", json=usage))


def _amounts(preview):
    return {line["label"]: line["amount"] for line in preview["line_items"]}


def test_a_preview_uses_the_saved_rates_and_bills_nobody(admin_client):
    ok(admin_client.put("/api/utilities/settings", json=RATES))
    bills = sql("SELECT count(*) FROM municipal_bills")
    amounts = _amounts(_preview(admin_client, water_consumption=3000))
    assert (amounts["WATER CONSUMPTION"], amounts["SEWER CONSUMPTION"]) == ("$15.00", "$6.00")
    assert _amounts(_preview(admin_client, water_consumption=3000, sewer_consumption=1000))["SEWER CONSUMPTION"] == "$2.00"
    ok(admin_client.put("/api/utilities/settings", json={**RATES, "water_min_charge": 20}))
    assert _amounts(_preview(admin_client, water_consumption=3000))["WATER CONSUMPTION"] == "$20.00"
    assert sql("SELECT count(*) FROM municipal_bills") == bills


@pytest.mark.parametrize(("typed", "total"), [
    ({"previous_balance": 10.006}, "$10.01"),
    ({"previous_balance": 20, "payments": 10.006}, "$9.99"),
    ({"previous_balance": 20, "adjustments": 10.006}, "$30.01"),
])
def test_amounts_typed_with_a_third_decimal_are_rounded_to_the_nearest_cent(admin_client, typed, total):
    ok(admin_client.put("/api/utilities/settings", json=RATES))
    assert _preview(admin_client, **typed)["total_due_display"] == total


@pytest.mark.parametrize("usage", [{"water_consumption": -1}, {"sewer_consumption": -1}, {"payments": 10_000_001}])
def test_impossible_usage_is_refused(admin_client, usage):
    assert admin_client.post("/api/utilities/calculate", json=usage).status_code == 422


def test_mailing_a_batch_asks_once_with_the_counts(admin_client, monkeypatch):
    from app.modules.utilities import mailing

    batch = import_batch(admin_client, rows=5)["batch_id"]
    url = f"/api/utilities/batches/{batch}/mail"
    monkeypatch.setattr(mailing, "_load_print_mail_runtime", lambda conn: (True, "lob", "key", {}))
    ids = [row for row, in _rows(batch)]
    sql("UPDATE utility_statements SET statement_meta = statement_meta || '{\"paperless_only\": true}' WHERE bill_id = %s", ids[0])
    sql("UPDATE utility_statements SET statement_meta = statement_meta - 'mailing_address_line1' - 'mailing_address_line2' WHERE bill_id = %s", ids[1])
    sql("UPDATE utility_accounts SET mailing_address_line1 = '' WHERE account_number = (SELECT account_number FROM municipal_bills WHERE id = %s)", ids[1])
    question = asked(admin_client.post(url))
    assert question["title"] == f"Mail 3 statements of batch {batch} through lob?"
    assert question["because"][0] == "Left out: 1 paperless, 1 with no full mailing address."
    assert sql("SELECT count(*) FROM utility_statements WHERE mail_job_id <> ''") == (0,)

    # The next request goes on with the same batch when it says how many letters it was told are left.
    monkeypatch.setattr(mailing, "_send_letter_to_print_mail_api", lambda *args, **kwargs: "ltr_1")
    sql("UPDATE utility_statements SET mail_status = 'mailed' WHERE bill_id = %s", ids[2])
    assert ok(admin_client.post(f"{url}?remaining=2"))["sent_count"] == 2
    res = admin_client.post(url)
    assert (res.status_code, res.json()["detail"]) == (
        409, f"No statement of batch {batch} can be mailed: 3 already mailed, 1 paperless, 1 with no full mailing address.")
    assert admin_client.post("/api/utilities/batches/nothing/mail").status_code == 404


def _rows(batch):
    from app.db import pool

    with pool.connection() as conn:
        return conn.execute("SELECT bill_id FROM utility_statements WHERE batch_id = %s ORDER BY bill_id", (batch,)).fetchall()
