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

"""An amount typed without a dollar sign is shown as money."""

import pytest

from app.values.money import money_text
from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import pdf_text, sign_up


@pytest.mark.parametrize(("typed", "shown"), [
    ("12000", "$12,000.00"), (" $1,234.5 ", "$1,234.50"), ("0", "$0.00"), ("", ""), (None, ""),
    (" $50 per hour ", "$50 per hour"), ("Based on value", "Based on value"),
])
def test_only_a_plain_amount_is_rewritten(typed, shown):
    assert money_text(typed) == shown


def test_the_application_paper_shows_money(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, estimated_value="12000")
    sql("UPDATE permits SET fee_amount_cents = 7500 WHERE id = %s", permit["id"])
    text = pdf_text(admin_client.get(f"/api/permits/{permit['id']}/pdf").content)
    assert "$12,000.00" in text and "$75.00" in text


def test_emails_show_money(admin_client, api_app, monkeypatch):
    from app.modules.permits.notices import payment_request_text, received_text

    sent = collect(monkeypatch)
    owes = {"fee_summary": {"balance_due_cents": 120000}, "missing_documents": []}
    ways = {"payable": True, "stripe_enabled": True, "pay_url": "", "instructions": ""}
    assert "$1,200.00" in payment_request_text(owes, ways)
    assert "Fee Amount: $1,200.00\n" in received_text(owes, ways)

    applicant = sign_up(api_app)
    permit = make_permit(admin_client, applicant, fee="")
    sent.clear()
    edited = ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"fee_amount": "1200"}))
    assert any("$1,200.00" in m["body"] for m in to(sent, applicant.user["email"]))
    assert any("Fee -> $1,200.00" in f"{e['action']} {e['note']}" for e in edited["activity_log"])


@pytest.mark.parametrize(("kind", "item", "said"), [
    ({}, {"fee_amount": "1200"}, "Fee: $1,200.00"),
    ({}, {"fee_note": "Varies by size"}, "Fee: Varies by size"),
    ({}, {}, "Apply online"),
    # What applying costs, not the listed fee, when the category charges its own.
    ({"pricing_mode": "fixed_instant", "base_fee_cents": 12000, "state_surcharge_cents": 100}, {"fee_amount": "$75"}, "Fee: $121.00"),
])
def test_the_catalog_search_says_what_a_permit_costs(admin_client, kind, item, said):
    made = ok(admin_client.post("/api/permits/admin/types", json={"name": "Shoreline", **kind}), 201)
    ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": made["id"], "name": "Boathouse", **item}), 201)
    found = ok(admin_client.get("/api/public/search?q=boathouse"))["results"]
    assert [r["subtitle"] for r in found] == [said]
