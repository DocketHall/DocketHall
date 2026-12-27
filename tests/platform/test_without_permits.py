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
"""Which staff may see and change which bills."""
"""Payments and sign-in work on a server that has no Permits module."""

import csv
import io

from tests.support.accounts import user_field
from tests.support.payments import make_bill, make_permit, ok, sql


def test_shared_code_asks_nothing_of_a_module_that_is_not_there(admin_client, applicant_client, anon_client, monkeypatch):
    from app import registry
    from app.auth.sessions import issue_email_verification_token
    from app.db import pool

    bill = make_bill(admin_client)["reference_number"]
    make_permit(admin_client, applicant_client)
    sql("UPDATE permit_portal_settings SET payment_url = 'https://pay.example/permits' WHERE id = 1")
    monkeypatch.setattr(registry, "_REGISTERED", {k: m for k, m in registry._REGISTERED.items() if k != "permits"})

    report = "/api/payments/reconciliation.csv"
    assert [r["Reference #"] for r in csv.DictReader(io.StringIO(admin_client.get(report).content.decode("utf-8-sig")))] == [bill]
    assert admin_client.get(report, params={"bill_type": "permit"}).status_code == 403
    assert ok(anon_client.get("/api/payments/config"))["external_payment_url"] == ""

    name = ok(applicant_client.get("/api/me"))["username"]
    user_id = sql("UPDATE users SET email = 'pat@example.com', email_verified = FALSE WHERE username = %s RETURNING id", name)[0]
    with pool.connection() as conn:
        body = issue_email_verification_token(conn, user_id, name, "pat@example.com", "http://localhost")[2]
    token = body.split("verify_email=")[1].split()[0]
    ok(applicant_client.post("/api/email-verification/confirm", json={"token": token}))
    assert user_field(user_id, "email_verified") is True
