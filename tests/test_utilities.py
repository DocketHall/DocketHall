# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from app.utilities import calculate_utility_charges
from app.payments import _render_bill_pdf


class UtilityBillingTests(unittest.TestCase):
    def test_calculate_utility_charges_birchwood_example(self):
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
            water_consumption=7298,
            previous_balance=190.80,
            payments=190.80,
            adjustments=0.0,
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

    def test_render_utility_statement_pdf(self):
        bill = {
            "reference_number": "UTIL-TEST1234",
            "bill_type": "utility",
            "account_number": "8192-01",
            "payer_name": "RYAN HANKINS",
            "service_address": "183 WILDWOOD AVE",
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
                "utility_name": "CITY OF BIRCHWOOD VILLAGE",
                "utility_address_line1": "207 BIRCHWOOD AVENUE",
                "utility_address_line2": "BIRCHWOOD, MN 55110",
                "billing_phone": "(612) 782-3318",
                "water_emergency_phone": "(651) 426-9386",
                "sewer_emergency_phone": "(651) 755-9828",
                "customer_name": "RYAN HANKINS",
                "mailing_address_line1": "183 WILDWOOD AVE",
                "mailing_address_line2": "BIRCHWOOD MN 55110",
                "billing_date": "11/19/2026",
                "due_date": "01/05/2027",
                "account_number": "8192-01",
                "billing_cycle": "1",
                "service_address": "183 WILDWOOD AVE",
                "service_period": "From: 08/16/2026 To: 11/16/2026",
                "previous_balance_display": "$190.80",
                "payments_display": "$190.80CR",
                "adjustments_display": "—",
                "meter_readings": [
                    {
                        "meter_id": "79489070",
                        "prev_date": "08/16/2026",
                        "cur_date": "11/16/2026",
                        "prev_read_display": "127,001",
                        "cur_read_display": "132,384",
                        "consumption_display": "5383",
                    }
                ],
                "total_consumption_display": "7,298",
                "after_due_date_amount": "$200.16",
                "late_penalty_pct": 5,
                "promo_notice": "NEW!!! $3.00 CREDIT FOR DIRECT WITHDRAWAL ACCOUNTS! CONTACT 612-782-3301 TO SIGN UP",
                "payable_to": "CITY OF BIRCHWOOD VILLAGE",
                "remit_to_name": "CITY OF ST. ANTHONY",
                "remit_to_address_line1": "3301 SILVER LAKE RD., NE",
                "remit_to_address_line2": "ST. ANTHONY, MN 55418",
            },
        }
        pdf = _render_bill_pdf(bill)
        self.assertTrue(pdf.startswith(b"%PDF-1."))
        self.assertGreater(len(pdf), 1000)


if __name__ == "__main__":
    unittest.main()
