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


"""The list of imported statement batches, and printing one of them."""

import pytest

from tests.support.payments import import_batch, make_bill, ok, sql

BATCHES = "/api/utilities/batches"


def test_batches_are_listed_newest_first_with_what_is_paid(admin_client):
    make_bill(admin_client, bill_type="utility")  # in no batch
    old = import_batch(admin_client, rows=2, billing_date="2026-11-19")
    sql("UPDATE municipal_bills SET created_at = created_at - interval '1 day'")
    new = import_batch(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{old['bills'][0]['id']}/record-payment", json={"payment_amount": "10"}))
    listed = ok(admin_client.get(BATCHES))
    assert all(b.pop("created_at") for b in listed)
    assert listed == [
        {"batch_id": new["batch_id"], "bill_count": 1, "paid_count": 0, "held_count": 0, "billing_date": "", "pdf_url": new["pdf_url"]},
        {"batch_id": old["batch_id"], "bill_count": 2, "paid_count": 1, "held_count": 0, "billing_date": "2026-11-19", "pdf_url": old["pdf_url"]},
    ]


def test_part_of_a_batch_is_printed_in_order(admin_client, monkeypatch):
    printed = []
    monkeypatch.setattr("app.modules.utilities.billing.render_utility_batch_pdf", lambda bills, _other_format, _pay_page: printed.append(bills) or b"%PDF-")
    batch = import_batch(admin_client, rows=3)
    res = admin_client.get(batch["pdf_url"], params={"limit": 2, "offset": 1})
    assert (res.content, res.headers["content-type"], res.headers["cache-control"]) == (b"%PDF-", "application/pdf", "private, no-store")
    assert [b["id"] for b in printed[0]] == [b["id"] for b in batch["bills"][1:]]
    assert admin_client.get(batch["pdf_url"], params={"offset": 3}).status_code == 404


@pytest.mark.parametrize("limit", [0, 501])
def test_a_batch_is_printed_in_parts_of_at_most_500(admin_client, limit):
    assert admin_client.get(f"{BATCHES}/B-1/statements.pdf", params={"limit": limit}).status_code == 422
