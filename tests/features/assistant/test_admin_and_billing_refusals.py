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

"""What the administrator and billing tools refuse, and what the audit log says they did."""

import pytest
from app import registry
from app.ai_assistant import billing_tools

from tests.support.assistant import ADMIN, done, refused, sql

pytestmark = pytest.mark.usefixtures("admin_client")

OUT_OF_RANGE = "amount_paid must be a finite value between $0.01 and $1,000,000"


def a_citation():
    return done("create_citation", payer_name="Pat", description="Parking", amount_due="50")["reference_number"]


def saved(reference):
    return sql("SELECT amount_due_cents, amount_paid_cents, payment_status FROM municipal_bills WHERE reference_number = %s",
               reference)[0]


def test_a_meeting_time_is_refused_where_there_are_no_agendas(monkeypatch):
    monkeypatch.setattr(registry, "find_offer", lambda *_args, **_options: None)
    error = refused("update_branding", city_title="Oakridge", meeting_time="19:00")
    assert error == "There are no agendas here to set a meeting time or place for"


def test_an_active_account_that_is_not_an_administrator_does_not_count_as_one():
    sql("INSERT INTO users (username, email, password_hash, role) VALUES ('pat', 'pat@example.com', 'x', 'non_admin_staff')")
    support = {**ADMIN, "id": 0, "username": "support"}
    error = refused("update_user_role", support, username="admin", is_active=False)
    assert error == "Cannot disable the last active administrator"
    assert sql("SELECT is_active FROM users WHERE username = 'admin'") == [(True,)]


@pytest.mark.parametrize("word", ["gate.opened", "latch"])
def test_the_audit_log_is_searched_by_action_and_by_summary(word):
    for action, summary in (("gate.opened", "Lifted the latch"), ("pool.closed", "Drained it")):
        sql("INSERT INTO core_audit_log (actor_username, action, summary) VALUES ('pat', %s, %s)", action, summary)
    assert [e["action"] for e in done("list_audit_log", action_filter=word)["audit_log"]] == ["gate.opened"]


def test_the_audit_log_names_what_a_tool_made():
    page = done("create_page", title="Snow rules", body="Plow")["page_id"]
    assert sql("SELECT target_type, target_id FROM core_audit_log WHERE action = 'ai.create_page'") == [("city_pages", str(page))]


def test_a_payment_that_rounds_to_nothing_is_not_recorded():
    bill = a_citation()
    assert refused("record_bill_payment", reference_number=bill, amount_paid="0.004") == OUT_OF_RANGE
    assert saved(bill) == (5000, None, "unpaid")


def test_a_bill_whose_kind_is_not_installed_is_left_alone(monkeypatch):
    bill = a_citation()
    monkeypatch.setattr(billing_tools, "find_bill_kind", lambda _kind: None)
    error = refused("record_bill_payment", reference_number=bill, amount_paid="5")
    assert error == "The module for citation bills is not installed."
    assert saved(bill) == (5000, None, "unpaid")


def test_changing_a_bill_that_does_not_exist_says_so():
    assert refused("update_bill", reference_number="UTL-0", amount_due="5") == "Bill or citation UTL-0 not found"


def test_a_bill_change_needs_something_to_change():
    assert refused("update_bill", reference_number=a_citation()) == "No fields provided to update"
