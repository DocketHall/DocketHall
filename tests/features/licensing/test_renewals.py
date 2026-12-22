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

"""Renewals."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from tests.support.paths import REPO

ROOT = REPO


class RenewalsTests(unittest.TestCase):
    def test_renewals_generate_validates_positive_fees_and_no_double_dollar(self):
        from app.permits.fees_and_renewals import RenewalsGenerateIn

        ok = RenewalsGenerateIn(
            default_license_fee="100.00",
            default_compliance_fee="$75.50",
            default_contractor_fee="1,250.00",
        )
        self.assertEqual(ok.default_license_fee, "$100.00")
        self.assertEqual(ok.default_compliance_fee, "$75.50")
        self.assertEqual(ok.default_contractor_fee, "$1250.00")

        for bad in ("0", "-10.00", "free", ""):
            with self.assertRaises(ValueError):
                RenewalsGenerateIn(default_license_fee=bad)

        src = (ROOT / "api" / "app" / "permits" / "fees_and_renewals.py").read_text(encoding="utf-8")
        self.assertNotIn("Renewal Fee: ${amt}", src)

    def test_bulk_reminders_require_not_demo_mode_and_cooldown(self):
        from app.permits.compliance import send_compliance_program_reminders, send_contractor_renewal_reminders

        for fn in (send_contractor_renewal_reminders, send_compliance_program_reminders):
            with patch("app.permits.compliance.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
                with self.assertRaises(HTTPException) as ctx:
                    fn(MagicMock(), {"username": "admin", "role": "admin"})
                self.assertEqual(ctx.exception.status_code, 403)

        comp_src = (ROOT / "api" / "app" / "permits" / "compliance.py").read_text(encoding="utf-8")
        self.assertIn("permits_contractor_reminders", comp_src)
        self.assertIn("permits_compliance_reminders", comp_src)
