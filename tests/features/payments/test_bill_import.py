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

"""Bill import."""

from __future__ import annotations

import asyncio
import sys
import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from tests.support.paths import REPO


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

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


def test_csv_template_uses_dates_that_the_import_accepts(admin_client):
    template = admin_client.get("/api/utilities/csv-template").text
    assert "2027-01-05" in template
    assert "01/05/2027" not in template


def test_bill_import_lists_rejected_rows(admin_client):
    ref = f"IMP-{_uid()}"
    csv_text = (
        "reference_number,bill_type,amount_due,due_date\n"
        f"{ref}-1,citation,35.00,12/01/2026\n{ref}-2,citation,lots,2026-12-01\n{ref}-3,citation,35.00,someday\n"
    )
    data = admin_client.post("/api/payments/bills/import-csv", files={"file": ("b.csv", csv_text, "text/csv")}).json()
    assert (data["created"], data["skipped"]) == (1, 2)
    assert [(e["row"], e["reference_number"]) for e in data["errors"]] == [(3, f"{ref}-2"), (4, f"{ref}-3")]


class BillImportTests(unittest.TestCase):
    def test_import_bills_csv_skips_terminal_bills_and_syncs_utility_accounts(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app import utilities
        from app.payments import bills

        csv_body = (
            "reference_number,bill_type,account_number,payer_name,payer_email,service_address,description,amount_due,due_date\n"
            "UTIL-PAID-1,utility,ACCT-100,Jane Paid,jane@example.com,100 Main,Water,99.00,2026-12-31\n"
            "UTIL-TAX-1,utility,ACCT-200,Bob Tax,bob@example.com,200 Main,Water,55.00,2026-12-31\n"
            "UTIL-NEW-1,utility,ACCT-300,Sam New,sam@example.com,300 Main,Water,75.00,2026-12-31\n"
        ).encode("utf-8")

        fake_file = MagicMock()
        fake_file.read = AsyncMock(return_value=csv_body)
        inserted_refs: list[str] = []

        class _CsvConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT id, bill_type, payment_status, account_number" in s:
                    ref = params[0]
                    if ref == "UTIL-PAID-1":
                        res.fetchone.return_value = (1, "utility", "paid", "ACCT-100")
                    elif ref == "UTIL-TAX-1":
                        res.fetchone.return_value = (2, "utility", "certified_to_tax", "ACCT-200")
                    else:
                        res.fetchone.return_value = None
                elif "INSERT INTO municipal_bills" in s:
                    inserted_refs.append(params[0])
                    res.fetchone.return_value = (3,)
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _CsvConn()
        sync_mock = MagicMock()
        email_mock = MagicMock()
        user = {"username": "admin", "role": "admin", "permissions": ["*"]}

        with (
            patch("app.auth.is_demo_mode", return_value=False),
            patch.object(bills, "pool", fake_pool),
            patch.object(bills, "record_audit"),
            patch.object(utilities, "sync_utility_account_balance", sync_mock),
            patch("app.integrations.send_direct_email", email_mock),
        ):
            res = asyncio.run(
                bills.import_bills_csv(
                    request=MagicMock(),
                    file=fake_file,
                    send_emails=True,
                    user=user,
                )
            )

        self.assertEqual(res["created"], 1)
        self.assertEqual(res["updated"], 0)
        self.assertEqual(res["skipped"], 2)
        self.assertEqual(res["emailed"], 1)
        self.assertEqual(inserted_refs, ["UTIL-NEW-1"])
        sync_mock.assert_called_once()
        self.assertEqual(sync_mock.call_args.args[1], "ACCT-300")
        email_mock.assert_called_once()

    def test_num_field_rejects_nan_inf_and_out_of_range(self):
        from app import utilities

        self.assertEqual(utilities._num_field({"amt": "123.45"}, "amt"), 123.45)
        self.assertEqual(utilities._num_field({"amt": "$1,234.50"}, "amt"), 1234.50)
        self.assertEqual(utilities._num_field({"amt": ""}, "amt"), 0.0)
        for bad in ("NaN", "nan", "Inf", "-Infinity", "1e12", "-1e12"):
            with self.assertRaises(ValueError):
                utilities._num_field({"amt": bad}, "amt")
