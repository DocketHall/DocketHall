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
from unittest.mock import patch

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.permits import catch_mail, limit_rates, make_expiring_license
from tests.support.questions import agree

from app.refusals import NotAllowed, Refusal


def test_a_renewal_notice_shows_the_fee_with_one_dollar_sign(admin_client, applicant_client, monkeypatch):
    make_expiring_license(admin_client, applicant_client)
    mail = catch_mail(monkeypatch)
    ok(agree(admin_client, "POST", "/api/permits/renewals/generate", json={}))
    # A set: the fake mailer also keeps the notice that the question took back.
    (subject, body), = {(subject, body) for _, subject, body in mail if "Renewal Fee" in body}
    assert "Renewal Notice and Bill" in subject and "Payment Link" not in subject  # the link leads to the account
    assert "Renewal Fee: $100.00\n" in body


@pytest.mark.parametrize("path", ["contractors/send-reminders", "compliance-programs/send-reminders", "reports/send-daily-digest"])
def test_bulk_mail_cannot_be_sent_twice_in_a_row(admin_client, monkeypatch, path):
    mail_settings()
    limit_rates(monkeypatch)
    sql("INSERT INTO contractor_licenses (license_number, business_name, email, license_expires_at) "
        "VALUES ('L-1', 'Fence Co', 'fence@example.com', CURRENT_DATE - 1)")
    sql("INSERT INTO recurring_compliance_programs (program_type, property_address, local_agent_email, next_inspection_date, status) "
        "VALUES ('Fire Safety', '12 Elm St', 'agent@example.com', '2020-01-01', 'active')")
    monkeypatch.setattr("app.messages.mail.resolve_event_recipients", lambda *_: ["clerk@example.com"])
    # Being asked does not count as sending.
    assert admin_client.post(f"/api/permits/{path}").json()["question"]
    assert sql("SELECT count(*) FROM core_outbox") == (0,)
    assert [agree(admin_client, "POST", f"/api/permits/{path}").status_code for _ in range(2)] == [200, 429]
    assert sql("SELECT count(*) FROM core_outbox") == (1,)


class RenewalsTests(unittest.TestCase):
    def test_renewals_generate_validates_positive_fees_and_fees(self):
        from app.modules.permits.renewals.renewing import RenewalsGenerateIn

        ok = RenewalsGenerateIn(
            default_license_fee="100.00",
            default_compliance_fee="$75.50",
            default_contractor_fee="1,250.00",
        )
        self.assertEqual(ok.default_license_fee, 10000)
        self.assertEqual(ok.default_compliance_fee, 7550)
        self.assertEqual(ok.default_contractor_fee, 125000)

        for bad in ("0", "-10.00", "free", ""):
            with self.assertRaises(ValueError):
                RenewalsGenerateIn(default_license_fee=bad)

    def test_bulk_reminders_require_not_demo_mode(self):
        from app.modules.permits.renewals.reminder_routes import send_compliance_program_reminders, send_contractor_renewal_reminders

        for fn in (send_contractor_renewal_reminders, send_compliance_program_reminders):
            with patch("app.modules.permits.renewals.reminder_routes.require_not_demo_mode", side_effect=NotAllowed(
                "demo",
            )):
                with self.assertRaises(Refusal) as ctx:
                    fn({"username": "admin", "role": "admin"})
                self.assertEqual(ctx.exception.status_code, 403)
