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

"""A permit issued on payment sends the same notices as one whose status staff change."""
import pytest

from app import stripe_api
from tests.support.outbox import mail_settings
from tests.support.payments import WEBHOOK_SECRET, deliver, event, ok, sql, uid
from tests.support.permits import sign_up


@pytest.fixture
def applicant(admin_client, api_app, monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    mail_settings()
    sql("INSERT INTO outbound_webhooks (name, target_url, events) "
        "VALUES ('Hook', 'https://hooks.example.com/a', '[\"permit.status_changed\"]'::jsonb)")
    return sign_up(api_app)


def instant_permit(admin, applicant):
    """A submitted permit that is issued as soon as its $40 is paid."""
    kind = ok(admin.post("/api/permits/admin/types", json={
        "name": f"Instant {uid()}", "pricing_mode": "fixed_instant", "base_fee_cents": 4000, "auto_issue_on_payment": True,
    }), 201)
    use = ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": "Any", "fee_amount": "$40.00"}), 201)
    return ok(applicant.post("/api/permits", json={
        "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Alex Applicant",
        "property_address": "4 Instant Way", "accepted_terms": True,
    }), 201)


def pay(how, permit, admin, anon):
    if how == "ledger":
        ok(admin.post(f"/api/permits/{permit['id']}/fees",
                      json={"entry_type": "payment", "description": "Check", "amount_dollars": 40}), 201)
    elif how == "marked paid":
        fee = permit["fee_entries"][0]["id"]
        ok(admin.patch(f"/api/permits/{permit['id']}/fees/{fee}", json={"status": "paid", "amount_paid_dollars": 40}))
    else:
        paid = event("permit", permit["id"], 4000, session_id=f"cs_test_{permit['id']}")
        ok(deliver(anon, paid))
        ok(deliver(anon, paid))  # Stripe may report a payment twice


def status_emails(person):
    return sql("SELECT array_agg(subject) FROM core_outbox WHERE kind = 'email' AND recipient = %s "
               "AND subject LIKE '%%Status Updated%%'", person.user["email"])[0] or []


def status_webhooks():
    return sql("SELECT count(*) FROM core_outbox WHERE kind = 'webhook' AND label = 'permit.status_changed'")[0]


HOW = pytest.mark.parametrize("how", ["ledger", "marked paid", "online"])


@HOW
def test_the_applicant_and_the_webhooks_hear_once(admin_client, anon_client, applicant, how):
    permit = instant_permit(admin_client, applicant)
    pay(how, permit, admin_client, anon_client)
    assert status_emails(applicant) == [f"[DocketHall] Permit {permit['permit_number']} Status Updated: Issued"]
    assert status_webhooks() == 1


@HOW
def test_a_notice_that_cannot_be_saved_leaves_the_payment(admin_client, anon_client, applicant, monkeypatch, how):
    permit = instant_permit(admin_client, applicant)

    def broken(*_, conn, **__):
        conn.execute("SELECT 1 / 0")  # an error that would spoil the whole transaction

    monkeypatch.setattr("app.modules.permits.status_changes.send_direct_email", broken)
    pay(how, permit, admin_client, anon_client)
    assert sql("SELECT status, payment_status FROM permits WHERE id = %s", permit["id"]) == ("issued", "paid")
    assert status_emails(applicant) == []
