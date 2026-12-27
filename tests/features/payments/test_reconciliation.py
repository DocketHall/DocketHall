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

"""Reconciliation."""

from __future__ import annotations

import csv
import io
import uuid

import pytest
from app.db import pool
from tests.support.questions import agree


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _reconciliation_row(client, gl: str) -> dict:
    summary = client.get("/api/payments/reconciliation").json()["summary"]
    return next(r for r in summary if r["gl_account_code"] == gl)

def _create_account(client, number: str, **over) -> dict:
    res = client.post(
        "/api/utilities/accounts",
        json={"account_number": number, "customer_name": "Water Customer", "service_address": f"{number} Main St", **over},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_public_share_card_and_gl_reconciliation(admin_client):
    n = agree(admin_client, "POST",
        "/api/notices",
        json={"title": "Share Card Notice", "category": "news", "summary": "OG test", "is_published": True},
    )
    assert n.status_code == 201
    nid = n.json()["id"]
    try:
        r_share = admin_client.get("/api/public/share-card", params={"path": f"/notices/{nid}"})
        assert r_share.status_code == 200
        assert "Share Card Notice" in r_share.text
    finally:
        agree(admin_client, "DELETE", f"/api/notices/{nid}")

    r_rec = admin_client.get("/api/payments/reconciliation", params={"bill_type": "permit"})
    assert r_rec.status_code == 200
    assert "summary" in r_rec.json()


def test_reconciliation_counts_every_bill(admin_client):
    gl = f"GL-{_uid()}"
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO municipal_bills (reference_number, bill_type, amount_due_cents, gl_account_code) "
            "SELECT %s || '-' || g, 'misc', 110, %s FROM generate_series(1, 2105) g",
            (gl, gl),
        )
    try:
        assert _reconciliation_row(admin_client, gl) == {
            "gl_account_code": gl, "count": 2105, "billed": "$2,315.50", "collected": "$0.00", "outstanding": "$2,315.50",
        }
        assert admin_client.get("/api/payments/reconciliation.csv").text.count(f"{gl}-") == 2105
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM municipal_bills WHERE gl_account_code = %s", (gl,))


def test_reconciliation_does_not_count_rolled_over_balances_twice(admin_client):
    gl = f"GL-{_uid()}"
    acct = _create_account(admin_client, f"REC-{_uid()}")
    body = {"account_id": acct["id"], "gl_account_code": gl, "line_items_override": [{"label": "Water", "amount": "50.00"}]}
    first = agree(admin_client, "POST", "/api/utilities/generate-bill", json=body).json()
    agree(admin_client, "POST", f"/api/payments/bills/{first['id']}/record-payment", json={"payment_amount": "20"})
    second = agree(admin_client, "POST", "/api/utilities/generate-bill", json=body).json()
    assert second["amount_due"] == "$80.00"
    row = _reconciliation_row(admin_client, gl)
    assert (row["billed"], row["collected"], row["outstanding"]) == ("$100.00", "$20.00", "$80.00")


def _bill(gl: str, status: str, due: int, paid: int) -> None:
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO municipal_bills (reference_number, bill_type, amount_due_cents, amount_paid_cents, payment_status, gl_account_code) "
            "VALUES (%s, 'misc', %s, %s, %s, %s)", (_uid(), due, paid, status, gl),
        )


@pytest.mark.parametrize(("status", "paid", "billed", "outstanding"), [
    ("unpaid", 0, "$100.00", "$100.00"),
    ("partial", 4000, "$100.00", "$60.00"),
    ("paid", 10000, "$100.00", "$0.00"),
    ("waived", 0, "$100.00", "$0.00"),
    ("waived", 4000, "$100.00", "$0.00"),
    ("refunded", 0, "$100.00", "$0.00"),
    ("certified_to_tax", 0, "$100.00", "$0.00"),
    ("rolled_over", 4000, "$40.00", "$0.00"),
])
def test_only_what_the_payer_still_owes_is_outstanding(admin_client, status, paid, billed, outstanding):
    """In the totals and in the file alike."""
    gl = f"GL-{_uid()}"
    _bill(gl, status, 10000, paid)
    row = _reconciliation_row(admin_client, gl)
    assert (row["billed"], row["collected"], row["outstanding"]) == (billed, f"${paid / 100:.2f}", outstanding)
    lines = csv.DictReader(io.StringIO(admin_client.get("/api/payments/reconciliation.csv").text))
    [line] = [r for r in lines if r["GL Account Code"] == gl]
    assert (line["Total Billed"], line["Collected"], line["Outstanding"]) == (row["billed"], row["collected"], row["outstanding"])


def test_paying_one_bill_too_much_does_not_hide_what_another_owes(admin_client):
    gl = f"GL-{_uid()}"
    _bill(gl, "paid", 10000, 15000)
    _bill(gl, "unpaid", 10000, 0)
    row = _reconciliation_row(admin_client, gl)
    assert (row["count"], row["billed"], row["collected"], row["outstanding"]) == (2, "$200.00", "$150.00", "$100.00")


@pytest.mark.parametrize("path", ["reconciliation", "reconciliation.csv"])
@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize("value", ["02/30/2027", "2027-02-30", "yesterday"])
def test_reconciliation_needs_real_dates(admin_client, path, field, value):
    res = admin_client.get(f"/api/payments/{path}", params={field: value})
    assert res.status_code == 400 and field in res.json()["detail"]
