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
"""What the assistant finds about decisions and spending."""

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.assistant import done, plain, refused, staff
from tests.support.payments import ok, sql

MEMBER = staff("agendas.view", "spending.view")


def claim(number, day, cents, vendor="Example Paving", check=""):
    sql("INSERT INTO spending_claims (number, claimed_on, vendor, check_number, approved, amount_cents) VALUES (%s, %s, %s, %s, TRUE, %s)",
        number, day, vendor, check, cents)


@pytest.fixture(autouse=True)
def empty(admin_client):
    for table in ("spending_claims", "spending_payments", "spending_approvals"):
        sql(f"DELETE FROM {table}")


def test_the_total_is_of_every_claim_found_and_not_only_of_those_listed():
    for n in range(21):
        claim(f"A{n}", "2026-03-02", 100 + n)
    claim("before", "2026-02-28", 5_000)
    claim("after", "2026-04-01", 5_000)
    claim("other", "2026-03-02", 5_000, vendor="Power Co")
    found = done("search_claims", MEMBER, query="paving", start_date="2026-03-01", end_date="2026-03-31")
    assert (found["how_many_were_found"], found["total_of_all_found"], len(found["claims"])) == (21, "$23.10", 20)
    assert done("search_claims", MEMBER, query="paving", start_date="2026-02-28", end_date="2026-04-01")["how_many_were_found"] == 23
    assert done("search_claims", MEMBER, query="nobody")["total_of_all_found"] == "$0.00"


def test_what_cannot_be_looked_up_is_refused():
    assert "start_date" in refused("search_claims", MEMBER, start_date="soon")
    assert "before" in refused("search_claims", MEMBER, start_date="2026-03-02", end_date="2026-03-01")
    assert "show must be one of" in refused("search_claims", MEMBER, show="over")
    assert "show must be one of" in refused("list_spending_approvals", MEMBER, show="late")
    assert "YYYY-MM" in refused("compare_checks_with_claims", MEMBER, month="March")
    assert "not found" in refused("get_spending_approval", MEMBER, approval_id=999_999)


def test_an_approval_is_told_with_its_invoices(admin_client):
    made = ok(admin_client.post("/api/spending/approvals", json={
        "purpose": "Oak Street", "vendor": "Example Paving", "decided_on": "2026-03-10", "reference": "Resolution 12", "limit": "1000", "month_limit": "950"}), 201)
    ok(admin_client.post(f"/api/spending/approvals/{made['id']}/invoices", json={"number": "A-1", "amount": "900", "invoiced_on": "2026-04-01"}), 201)
    listed, = done("list_spending_approvals", MEMBER, query="paving", show="near")["approvals"]
    assert (listed["limit"], listed["limit_per_month"], listed["spent"], listed["left"]) == ("$1,000.00", "$950.00", "$900.00", "$100.00")
    assert done("list_spending_approvals", MEMBER, show="over")["approvals"] == []
    found = done("get_spending_approval", MEMBER, approval_id=listed["id"])
    assert [(plain(i["number"]), i["amount"]) for i in found["invoices"]] == [("A-1", "$900.00")]
    assert [plain(d["approved_in"]) for d in found["decisions"]] == ["Resolution 12"]


def test_checks_are_compared_with_claims():
    sql("INSERT INTO spending_payments (number, paid_on, vendor, amount_cents) VALUES ('301', '2026-10-05', 'Example Paving', 1000), ('303', '2026-10-06', 'Payroll', 700)")
    claim("C1", "2026-10-05", 900, check="301")
    found = done("compare_checks_with_claims", MEMBER)
    assert (found["month"], found["check_numbers_passed_over"]) == ("2026-10", ["302"])
    assert [(d["check_number"], d["paid"], d["claimed"]) for d in found["amounts_that_differ"]] == [("301", "$10.00", "$9.00")]
    assert [p["check_number"] for p in found["payments_without_a_claim"]] == ["303"]


def test_a_member_finds_who_voted_how_but_no_drafts(admin_client):
    sql("DELETE FROM agendas")
    votes = [{"member": "Ann Lee", "vote": "aye"}, {"member": "Bo Ito", "vote": "nay"}, {"member": "Cy Ode", "vote": "aye"}]
    for title, published in (("Snow contract", True), ("Snow fence", False)):
        agenda = make_agenda(admin_client, title, title=title, meeting_date="2026-06-09")
        ok(admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}", json={"minutes_action": "Passed", "minutes_roll_call": votes}))
        if published:
            finalize(admin_client, agenda["id"])
            shown = agenda["id"]
    found, = done("search_decisions", MEMBER, query="snow")["decisions"]
    assert (plain(found["item"]), plain(found["votes"]), found["meeting_date"]) == ("Snow contract", "Aye: Ann Lee, Cy Ode; Nay: Bo Ito", "2026-06-09")
    assert found["minutes_link"] == f"/api/agendas/{shown}/minutes.pdf" and found["minutes_are_approved"] is False
    assert len(done("search_decisions", staff("agendas.manage"), query="snow")["decisions"]) == 2
    assert done("search_decisions", MEMBER, query="snow", only_unfinished=True)["decisions"] == []
