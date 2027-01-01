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

"""Permit emails say to pay the way the city takes payment."""

import pytest

from tests.support.payments import make_permit, ok, sql

CARD = "Please sign in to pay online by card."
NOTE = "Put the permit number in the memo."
PAGE = "https://pay.example/permits"


def configure(admin, *, card, page="", key="ok"):
    settings = ok(admin.get("/api/permits/admin/catalog"))["settings"]
    ok(admin.put("/api/permits/admin/settings", json={**settings, "payment_instructions": NOTE, "payment_url": page}))
    sql("INSERT INTO core_integrations (provider, enabled, last_status) VALUES ('stripe', %s, %s) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = EXCLUDED.enabled, last_status = EXCLUDED.last_status",
        card, "Stripe rejected the secret key" if key == "rejected" else "")


def request_text(permit):
    from app.db import pool
    from app.modules.permits.notices import build_payment_context, payment_request_text

    with pool.connection() as conn:
        return payment_request_text(permit, build_payment_context(conn, permit))


@pytest.mark.parametrize(("card", "page", "key", "says_card", "says_note", "says_page"), [
    (True, PAGE, "ok", True, False, False),
    (True, "", "ok", True, True, False),
    (False, PAGE, "ok", False, True, True),
    (True, PAGE, "rejected", False, True, True),
])
def test_instructions_match_how_payment_is_taken(admin_client, applicant_client, card, page, key,
                                                 says_card, says_note, says_page):
    permit = make_permit(admin_client, applicant_client)
    configure(admin_client, card=card, page=page, key=key)
    text = request_text(permit)
    assert (CARD in text, NOTE in text, "Pay online: https://pay.example" in text) == (says_card, says_note, says_page)


@pytest.mark.parametrize(("card", "says_note"), [(True, False), (False, True)])
def test_renewal_notices_follow_the_same_rule(admin_client, monkeypatch, card, says_note):
    from app.modules.permits.renewals import renewing as renewals

    sent = []
    monkeypatch.setattr(renewals, "send_direct_email", lambda to, subject, body, **_: sent.append(body))
    monkeypatch.setattr(renewals, "_collect_upcoming_renewals", lambda *_a, **_k: [{
        "category": "contractor", "category_label": "Contractor License", "reference": "C-1", "bill_reference": "REN-C-1",
        "bill_type": "license", "entity_name": "Acme", "email": "acme@example.com", "address": "1 Test St",
        "description": "Renewal", "expires_at": "2027-01-01", "fee_cents": 1000, "bill_exists": False,
    }])
    configure(admin_client, card=card, page=PAGE)
    renewals.run_recurring_renewals()
    [body] = sent
    assert (NOTE in body) is says_note
