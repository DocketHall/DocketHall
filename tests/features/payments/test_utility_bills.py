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

"""Utility bills."""

from __future__ import annotations

import unittest

from app.modules.utilities.rates import calculate_utility_charges
from app.modules.utilities.statement_pdfs import render_utility_batch_pdf
from app.payments.bill_pdfs import render_bill_pdf


class UtilityBillsTests(unittest.TestCase):
    def _sample_bill(self, acct: str, customer: str) -> dict:
        return {
            "reference_number": f"UTIL-{acct}",
            "bill_type": "utility",
            "account_number": acct,
            "payer_name": customer,
            "service_address": "123 MAPLE AVE",
            "amount_due": "$190.63",
            "due_date": "01/05/2027",
            "payment_status": "unpaid",
            "line_items": [
                {"label": "WATER CONSUMPTION", "amount": "$24.55"},
                {"label": "SEWER CONSUMPTION", "amount": "$36.27"},
                {"label": "SEWER MIN CHARGE", "amount": "$36.00"},
                {"label": "STATE SURCHARGE", "amount": "$3.81"},
                {"label": "WATER UTILITY USER FEE", "amount": "$65.00"},
                {"label": "LIFT STATION REPLACEMENT FEE", "amount": "$25.00"},
            ],
            "statement_meta": {
                "utility_name": "CITY OF OAKDALE",
                "utility_address_line1": "100 MAIN STREET",
                "utility_address_line2": "OAKDALE, MN 55000",
                "billing_phone": "(555) 010-0100",
                "water_emergency_phone": "(555) 010-0101",
                "sewer_emergency_phone": "(555) 010-0102",
                "customer_name": customer,
                "mailing_address_line1": "123 MAPLE AVE",
                "mailing_address_line2": "OAKDALE, MN 55000",
                "billing_date": "11/19/2026",
                "due_date": "01/05/2027",
                "account_number": acct,
                "billing_cycle": "1",
                "service_address": "123 MAPLE AVE",
                "service_period": "From: 08/16/2026 To: 11/16/2026",
                "previous_balance_display": "$190.80",
                "payments_display": "$190.80CR",
                "adjustments_display": "—",
                "meter_readings": [
                    {
                        "meter_id": "10000001",
                        "prev_date": "08/16/2026",
                        "cur_date": "11/16/2026",
                        "prev_read_display": "100,000",
                        "cur_read_display": "105,400",
                        "consumption_display": "5,400",
                    }
                ],
                "total_consumption_display": "5,400",
                "after_due_date_amount": "$200.16",
                "late_penalty_pct": 5,
                "promo_notice": "Sign up for autopay or pay online through the City Portal.",
                "payable_to": "CITY OF OAKDALE",
                "remit_to_name": "CITY OF OAKDALE UTILITY BILLING",
                "remit_to_address_line1": "P.O. BOX 100",
                "remit_to_address_line2": "OAKDALE, MN 55000",
            },
        }

    def test_calculate_utility_charges_example(self):
        settings = {
            "water_rate_per_unit": 3.3639,
            "water_unit_divisor": 1000,
            "water_min_charge": 0,
            "water_tiers": [],
            "sewer_rate_per_unit": 4.9698,
            "sewer_unit_divisor": 1000,
            "sewer_min_charge": 36.00,
            "fixed_charges": [
                {"label": "STATE SURCHARGE", "amount": 3.81},
                {"label": "WATER UTILITY USER FEE", "amount": 65.00},
                {"label": "LIFT STATION REPLACEMENT FEE", "amount": 25.00},
            ],
            "late_penalty_pct": 5.0,
        }
        res = calculate_utility_charges(
            settings,
            outside_city=False,
            water_consumption=7298,
            previous_balance_cents=19080,
            payments_cents=19080,
        )
        self.assertEqual(res["previous_balance_display"], "$190.80")
        self.assertEqual(res["payments_display"], "$190.80CR")
        self.assertEqual(res["adjustments_display"], "—")
        self.assertEqual(res["total_due_display"], "$190.63")
        labels = [it["label"] for it in res["line_items"]]
        self.assertEqual(
            labels,
            [
                "WATER CONSUMPTION",
                "SEWER CONSUMPTION",
                "SEWER MIN CHARGE",
                "STATE SURCHARGE",
                "WATER UTILITY USER FEE",
                "LIFT STATION REPLACEMENT FEE",
            ],
        )

    def test_render_utility_statement_and_batch_pdf(self):
        b1 = self._sample_bill("1001-01", "JANE DOE")
        b2 = self._sample_bill("1001-02", "JOHN SMITH")
        single_pdf = render_bill_pdf(b1)
        batch_pdf = render_utility_batch_pdf([b1, b2])
        self.assertTrue(single_pdf.startswith(b"%PDF-1."))
        self.assertTrue(batch_pdf.startswith(b"%PDF-1."))
        self.assertGreater(len(batch_pdf), len(single_pdf))


def test_a_statement_has_no_line_for_what_is_not_charged():
    settings = {"fixed_charges": [
        {"label": "STATE SURCHARGE", "amount": 3.81}, {"label": "DROPPED FEE", "amount": 0}, {"label": "  ", "amount": 5},
    ]}
    res = calculate_utility_charges(settings, outside_city=False, water_consumption=0)
    assert [it["label"] for it in res["line_items"]] == ["STATE SURCHARGE"]
