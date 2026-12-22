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
"""The bills residents see in their account."""

from tests.support.payments import make_bill, ok, sql, turn_off


def test_my_account_leaves_out_bills_of_modules_that_are_off(admin_client, applicant_client):
    me = ok(applicant_client.get("/api/me"))
    sql("UPDATE users SET email_verified = TRUE WHERE username = %s", me["username"])
    for bill_type in ("utility", "citation", "license", "misc"):
        make_bill(admin_client, bill_type=bill_type, payer_email=me["email"])
    make_bill(admin_client, bill_type="misc", payer_email="other@example.com")
    shown = {"utility", "citation", "license", "misc"}
    for module, bill_type in ((None, None), ("utilities", "utility"), ("citations", "citation"), ("licensing", "license")):
        if module:
            turn_off(module)
        shown.discard(bill_type)
        bills = ok(applicant_client.get("/api/my-account/summary"))["bills"]
        assert sorted(b["bill_type"] for b in bills) == sorted(shown)
