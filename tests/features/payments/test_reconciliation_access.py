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

"""Who can read bills and the reconciliation report."""

from __future__ import annotations

import csv

import pytest

from tests.support.integrations import staff


def test_payments_bills_and_gl_reconciliation(anon_client, applicant_client, admin_client):
    assert anon_client.get("/api/payments/config").status_code == 200
    assert anon_client.get("/api/payments/bills/public-lookup?q=UTIL").status_code == 200
    assert anon_client.get("/api/payments/reconciliation").status_code in (401, 403)
    assert applicant_client.get("/api/payments/reconciliation").status_code == 403

    assert admin_client.get("/api/payments/bills").status_code == 200
    assert admin_client.get("/api/payments/reconciliation").status_code == 200

    tpl = admin_client.get("/api/payments/bills/import-template.csv")
    assert tpl.status_code == 200
    assert "text/csv" in tpl.headers.get("content-type", "")

    rec_csv = admin_client.get("/api/payments/reconciliation.csv")
    assert rec_csv.status_code == 200
    assert "text/csv" in rec_csv.headers.get("content-type", "")


@pytest.mark.parametrize(("permission", "kinds"), [
    ("citations.manage", ["citation"]), ("utilities.manage", ["utility"]), ("billing.manage", ["utility", "citation", "license"]),
])
def test_the_import_template_shows_only_bills_that_this_person_may_import(api_client, permission, kinds):
    response = staff(permission).get("/api/payments/bills/import-template.csv")
    assert response.status_code == 200
    rows = csv.DictReader(response.content.decode("utf-8-sig").splitlines())
    assert [row["bill_type"] for row in rows] == kinds
