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

"""A bill entered with an email address on file is sent to it."""

from datetime import date, timedelta

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import make_account, make_bill, ok, uid


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.mark.parametrize("kind", ["citation", "utility"])
def test_a_bill_entered_by_staff(admin_client, sent, kind):
    bill = make_bill(admin_client, bill_type=kind, payer_email="dana@example.com", due_date="2099-03-05", description="Water")
    (mail,) = to(sent, "dana@example.com")
    ref = bill["reference_number"]
    assert mail["subject"] == f"[DocketHall] New {kind.title()} Statement — {ref}"
    assert "Hello Pat Payer,\n\n" in mail["body"] and "\\n" not in mail["body"]
    assert "$100.00" in mail["body"] and "Due date: March 5, 2099." in mail["body"]
    assert SITE in mail["body"] and ref in mail["body"]


def test_a_bill_without_an_address_sends_nothing(admin_client, sent):
    make_bill(admin_client)
    assert sent == []


def test_an_imported_utility_statement(admin_client, sent):
    number = f"CSV-{uid()}"
    due = date.today() + timedelta(days=30)
    text = f"account_number,customer_name,customer_email,due_date,previous_balance\n{number},Ann Able,ann@example.com,{due},100.00\n"
    ok(admin_client.post("/api/utilities/import-csv", files={"file": ("u.csv", text, "text/csv")}), 201)
    (mail,) = to(sent, "ann@example.com")
    assert "$100.00" in mail["body"]


def test_a_generated_utility_statement(admin_client, sent):
    account = make_account(admin_client, customer_email="lee@example.com")
    ok(admin_client.post("/api/utilities/generate-bill", json={
        "account_id": account["id"], "due_date": "2099-03-05", "line_items_override": [{"label": "Water", "amount": "20.00"}]}), 201)
    (mail,) = to(sent, "lee@example.com")
    assert "$20.00" in mail["body"]
