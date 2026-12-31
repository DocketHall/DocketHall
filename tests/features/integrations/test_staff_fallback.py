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

"""What the public sends in is never silent: with nobody chosen, everyone who handles it is emailed."""

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import make_bill, ok, sql, uid
from tests.support.permits import sign_up

ROUTING = "/api/integrations/notifications/"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def complaint(anon, admin):
    ok(anon.post("/api/complaints/public", json={"conduct_description": "Tall grass"}))


def work_order(anon, admin):
    ok(anon.post("/api/complaints/work-orders/public", json={"description": "Pothole", "location": "12 Elm St"}), 201)


def contest(anon, admin):
    ref = make_bill(admin, service_address="9 Pine St", reference_number=f"CIT-{uid()}")["reference_number"]
    ok(anon.post("/api/payments/public/bills/contest", json={
        "reference_number": ref, "reason": "Not my car", "contact_email": "pat@example.com", "verify": "Payer"}))


INCOMING = [("complaints", "complaints.manage", "complaints_submitted", complaint),
            ("complaints", "complaints.work_orders", "complaints_work_order", work_order),
            ("citations", "citations.manage", "citations_contested", contest)]


@pytest.mark.parametrize(("module", "permission", "event", "send_in"), INCOMING, ids=[c[2] for c in INCOMING])
@pytest.mark.parametrize("chosen", ["nobody", "a person", "an address"])
def test_who_is_emailed(admin_client, anon_client, api_app, sent, module, permission, event, send_in, chosen):
    handlers = [sign_up(api_app, "non_admin_staff", permission).user for _ in range(2)]
    outsider = sign_up(api_app, "non_admin_staff").user
    gone = sign_up(api_app, "non_admin_staff", permission).user
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", gone["id"])
    if chosen != "nobody":
        rule = {"user_ids": [handlers[0]["id"]]} if chosen == "a person" else {"extra_emails": "office@example.com"}
        ok(admin_client.put(ROUTING + module, json={"rules": {event: rule}}))
    sent.clear()
    send_in(anon_client, admin_client)
    emailed = {who: bool(to(sent, person["email"])) for who, person in
               [("first", handlers[0]), ("second", handlers[1]), ("outsider", outsider), ("gone", gone)]}
    assert emailed == {"first": chosen != "an address", "second": chosen == "nobody", "outsider": False, "gone": False}
    assert bool(to(sent, "office@example.com")) == (chosen == "an address")


def test_other_events_go_only_to_those_chosen(api_app):
    from app.db import pool
    from app.messages.mail import resolve_event_recipients

    sign_up(api_app, "non_admin_staff", "complaints.manage")
    with pool.connection() as conn:
        assert resolve_event_recipients(conn, "complaints_escalated") == []


def test_a_contest_notice_links_to_the_site(admin_client, anon_client, api_app, sent):
    handler = sign_up(api_app, "non_admin_staff", "citations.manage").user
    contest(anon_client, admin_client)
    assert SITE in to(sent, handler["email"])[0]["body"]
