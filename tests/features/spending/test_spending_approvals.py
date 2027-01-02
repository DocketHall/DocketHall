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

"""What the council approved, the invoices against it, and what is left."""

import csv
import io

import pytest

from tests.support.backup import download_archive, restore
from tests.support.days import day
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree, question, yes

URL = "/api/spending/approvals"
APPROVAL = {"purpose": "Resurface Oak Street", "vendor": "Example Paving", "decided_on": "2026-03-10", "reference": "Resolution 12", "limit": "$1,000.00"}


def approve(client, **over) -> dict:
    return ok(client.post(URL, json={**APPROVAL, **over}), 201)


def invoice(number="A-1", amount="$100.00", **over) -> dict:
    return {"number": number, "amount": amount, "invoiced_on": "2026-04-01", **over}


def add(client, approval, number="A-1", amount="$100.00", **over) -> dict:
    return ok(client.post(f"{URL}/{approval['id']}/invoices", json=invoice(number, amount, **over)), 201)


def read(client, approval) -> dict:
    return ok(client.get(f"{URL}/{approval['id']}"))


def refused(res, field) -> str:
    """What is said beside this field of the form."""
    assert res.status_code in (400, 422), res.text
    [problem] = res.json()["detail"]
    assert problem["loc"][-1] == field
    return problem["msg"]


def names(client, **params) -> list[str]:
    return [a["purpose"] for a in ok(client.get(URL, params=params))]


@pytest.fixture()
def two(admin_client):
    """Two approvals that are alike, each with an invoice."""
    made = [approve(admin_client) for _ in range(2)]
    for approval in made:
        add(admin_client, approval)
    return made


def test_a_new_city_has_the_module_but_switched_off(api_client):
    from app import registry
    from app.db import pool

    sql("DELETE FROM core_modules")
    with pool.connection() as conn:
        registry.add_missing_modules(conn)
    assert sql("SELECT enabled FROM core_modules WHERE module_id = 'spending'") == (False,)
    assert sql("SELECT enabled FROM core_modules WHERE module_id = 'records'") == (True,)


def test_a_demo_site_shows_it(api_client, monkeypatch):
    from app import registry

    monkeypatch.setattr(registry, "is_demo_mode", lambda: True)
    assert "spending" in registry._default_enabled_set()


def test_viewing_does_not_allow_changes_and_others_see_nothing(admin_client, two):
    first = two[0]
    viewer, other = staff("spending.view"), staff("records.manage")
    invoice_id = read(admin_client, first)["invoices"][0]["id"]
    assert len(ok(viewer.get(URL))) == 2
    assert read(viewer, first)["spent"] == "$100.00"
    assert viewer.get(f"{URL}.csv").status_code == 200
    for address in (URL, f"{URL}.csv", f"{URL}/{first['id']}"):
        assert other.get(address).status_code == 403
    for client in (viewer, other):
        for method, address, body in (
            ("POST", URL, APPROVAL), ("PATCH", f"{URL}/{first['id']}", {"purpose": "Other"}), ("DELETE", f"{URL}/{first['id']}", None),
            ("POST", f"{URL}/{first['id']}/decisions", APPROVAL), ("POST", f"{URL}/{first['id']}/invoices", invoice("A-2")),
            ("DELETE", f"{URL}/{first['id']}/invoices/{invoice_id}", None),
        ):
            assert client.request(method, address, json=body).status_code == 403
    assert read(admin_client, first)["invoice_count"] == 1


def test_an_approval_keeps_what_was_decided(admin_client):
    made = approve(admin_client, account_code=" 101-4300 ", ends_on="2099-12-31")
    assert (made["limit"], made["spent"], made["left"], made["percent"], made["level"]) == ("$1,000.00", "$0.00", "$1,000.00", 0, "within")
    assert (made["account_code"], made["ends_on"], made["ended"], made["status"]) == ("101-4300", "2099-12-31", False, "open")
    assert [(d["decided_on"], d["reference"], d["limit"]) for d in made["decisions"]] == [("2026-03-10", "Resolution 12", "$1,000.00")]
    assert "a limit of $1,000.00, from Resolution 12" in sql("SELECT summary FROM core_audit_log WHERE action = 'spending.approval_created'")[0]


def test_no_limit_has_to_be_said(admin_client):
    assert "above zero" in refused(admin_client.post(URL, json={**APPROVAL, "limit": ""}), "limit")
    assert "not both" in refused(admin_client.post(URL, json={**APPROVAL, "no_limit": True}), "limit")
    made = approve(admin_client, limit="", no_limit=True)
    after = add(admin_client, made, amount="$50,000.00")
    assert (after["limit"], after["left"], after["percent"], after["level"], after["spent"]) == ("", "", None, "no_limit", "$50,000.00")


@pytest.mark.parametrize(("amount", "level", "percent"), [
    ("$799.99", "within", 79), ("$800.00", "near", 80), ("$999.99", "near", 99), ("$1,000.00", "near", 100),
])
def test_up_to_exactly_the_limit_nothing_is_asked(admin_client, amount, level, percent):
    after = add(admin_client, approve(admin_client), amount=amount)
    assert (after["level"], after["percent"], after["spent"]) == (level, percent, amount)


def test_one_cent_past_the_limit_needs_a_reason(admin_client):
    made = approve(admin_client)
    add(admin_client, made, "A-1", "$600.00")
    url, body = f"{URL}/{made['id']}/invoices", invoice("A-2", "$400.01")
    asked = question(admin_client.post(url, json=body))
    assert asked["because"][0] == "With it, $1,000.01 is spent of $1,000.00: $0.01 more than was approved."
    assert len(asked["because"]) == 2
    assert read(admin_client, made)["spent"] == "$600.00"
    assert admin_client.post(url, json=body, headers=yes(asked, "ok")).status_code == 409
    after = ok(admin_client.post(url, json=body, headers=yes(asked, "Extra gravel was needed")), 201)
    assert (after["level"], after["left"], after["percent"]) == ("over", "-$0.01", 100)
    assert {i["number"]: i["past_reason"] for i in after["invoices"]} == {"A-1": "", "A-2": "Extra gravel was needed"}
    logged = sql("SELECT summary FROM core_audit_log WHERE action = 'spending.invoice_added' ORDER BY id DESC LIMIT 1")[0]
    assert logged == "Added invoice A-2 of $400.01 to “Resurface Oak Street”. Past the approval: Extra gravel was needed"


def test_an_approval_that_ended_yesterday_asks_and_one_that_ends_today_does_not(admin_client):
    from app.values.civic_time import city_today

    with_days = {"decided_on": "2026-03-10"}
    add(admin_client, approve(admin_client, **with_days, ends_on=city_today().isoformat()))
    past = approve(admin_client, **with_days, ends_on="2026-04-30")
    assert past["ended"]
    asked = question(admin_client.post(f"{URL}/{past['id']}/invoices", json=invoice()))
    assert asked["because"][0] == "The approval ended on 30 Apr 2026."
    assert len(asked["because"]) == 2


def test_the_same_invoice_number_counts_once_on_an_approval(admin_client, two):
    first, second = two
    said = refused(admin_client.post(f"{URL}/{first['id']}/invoices", json=invoice(" a-1 ", "$5.00")), "number")
    assert said == "Invoice a-1 is already here: $100.00, of 1 Apr 2026"
    add(admin_client, second, "A-2")
    add(admin_client, first, "A-2")  # the same number on another approval is another invoice


def test_raising_the_limit_keeps_the_earlier_decision(admin_client, two):
    first, second = two
    url = f"{URL}/{first['id']}/decisions"
    after = ok(admin_client.post(url, json={"decided_on": "2026-05-12", "reference": "Motion 4", "limit": "1500"}), 201)
    assert [(d["decided_on"], d["reference"], d["limit"]) for d in after["decisions"]] == [
        ("2026-05-12", "Motion 4", "$1,500.00"), ("2026-03-10", "Resolution 12", "$1,000.00"),
    ]
    assert (after["limit"], after["left"], after["approved_on"], after["decided_on"]) == ("$1,500.00", "$1,400.00", "2026-03-10", "2026-05-12")
    untouched = read(admin_client, second)
    assert (untouched["limit"], untouched["reference"], len(untouched["decisions"])) == ("$1,000.00", "Resolution 12", 1)
    assert "latest decision here is of 12 May 2026" in refused(admin_client.post(url, json={"decided_on": "2026-05-11", "reference": "Motion 3", "limit": "5"}), "decided_on")
    ok(admin_client.post(url, json={"decided_on": "2026-05-12", "reference": "Motion 5", "no_limit": True}), 201)
    assert read(admin_client, first)["level"] == "no_limit"
    logged = sql("SELECT summary FROM core_audit_log WHERE action = 'spending.limit_changed' ORDER BY id LIMIT 1")[0]
    assert logged == "“Resurface Oak Street” went from a limit of $1,000.00 to a limit of $1,500.00, from Motion 4"


def test_days_that_cannot_be_are_refused(admin_client, two):
    url = f"{URL}/{two[0]['id']}"
    ahead = "still to come"
    assert ahead in refused(admin_client.post(URL, json={**APPROVAL, "decided_on": day(2)}), "decided_on")
    assert ahead in refused(admin_client.post(f"{url}/decisions", json={**APPROVAL, "decided_on": day(2)}), "decided_on")
    assert ahead in refused(admin_client.post(f"{url}/invoices", json=invoice("A-2", invoiced_on=day(2))), "invoiced_on")
    before = "before the approval"
    assert before in refused(admin_client.post(URL, json={**APPROVAL, "ends_on": "2026-03-09"}), "ends_on")
    assert before in refused(admin_client.patch(url, json={"ends_on": "2026-03-09"}), "ends_on")
    assert ok(admin_client.patch(url, json={"ends_on": "2026-03-10"}))["ends_on"] == "2026-03-10"


def test_changing_one_approval_leaves_the_other(admin_client, two):
    first, second = two
    was = read(admin_client, second)
    after = ok(admin_client.patch(f"{URL}/{first['id']}", json={"vendor": "Sample Roads", "account_code": " 200 "}))
    assert (after["vendor"], after["account_code"], after["purpose"]) == ("Sample Roads", "200", "Resurface Oak Street")
    assert read(admin_client, second) == was
    [(summary,)] = [sql("SELECT summary FROM core_audit_log WHERE action = 'spending.approval_updated'")]
    assert summary == "Changed “Resurface Oak Street”: vendor: Example Paving -> Sample Roads; account code: none -> 200"
    ok(admin_client.patch(f"{URL}/{first['id']}", json={"vendor": "Sample Roads"}))
    assert sql("SELECT COUNT(*) FROM core_audit_log WHERE action = 'spending.approval_updated'") == (1,)


def test_a_closed_approval_takes_nothing_until_it_is_reopened(admin_client, two):
    first, second = two
    url = f"{URL}/{first['id']}"
    closed = ok(admin_client.patch(url, json={"status": "closed"}))
    invoice_url = f"{url}/invoices/{closed['invoices'][0]['id']}"
    for res in (
        admin_client.post(f"{url}/invoices", json=invoice("A-2")), admin_client.post(f"{url}/decisions", json=APPROVAL), admin_client.delete(invoice_url),
    ):
        assert res.status_code == 409 and "Reopen it first" in res.json()["detail"]
    add(admin_client, second, "A-2")
    ok(admin_client.patch(url, json={"status": "open"}))
    assert add(admin_client, first, "A-2")["spent"] == "$200.00"


def test_deleting_an_invoice_asks_and_takes_only_that_one(admin_client, two):
    first, second = two
    add(admin_client, first, "A-2", "$7.00")
    mine, other = read(admin_client, first)["invoices"], read(admin_client, second)["invoices"][0]
    url = f"{URL}/{first['id']}/invoices"
    assert admin_client.delete(f"{url}/{other['id']}").status_code == 404
    wanted = next(i for i in mine if i["number"] == "A-2")
    assert question(admin_client.delete(f"{url}/{wanted['id']}"))["title"] == "Delete invoice A-2 of $7.00?"
    assert read(admin_client, first)["spent"] == "$107.00"
    after = ok(agree(admin_client, "DELETE", f"{url}/{wanted['id']}"))
    assert ([i["number"] for i in after["invoices"]], after["spent"]) == (["A-1"], "$100.00")
    assert read(admin_client, second)["invoice_count"] == 1
    assert len(audits("spending.invoice_deleted")) == 1


def test_only_an_approval_without_invoices_can_be_deleted(admin_client, two):
    empty, beside = approve(admin_client, purpose="By mistake"), approve(admin_client, purpose="Kept")
    assert "Close it instead" in admin_client.delete(f"{URL}/{two[0]['id']}").json()["detail"]
    question(admin_client.delete(f"{URL}/{empty['id']}"))
    ok(agree(admin_client, "DELETE", f"{URL}/{empty['id']}"))
    assert admin_client.get(f"{URL}/{empty['id']}").status_code == 404
    assert names(admin_client) == [beside["purpose"], "Resurface Oak Street", "Resurface Oak Street"]


def test_an_approval_that_is_not_there(admin_client):
    for method, rest, body in (
        ("GET", "", None), ("PATCH", "", {"vendor": "A"}), ("DELETE", "", None), ("POST", "/decisions", APPROVAL), ("POST", "/invoices", invoice()),
    ):
        assert admin_client.request(method, f"{URL}/999{rest}", json=body).status_code == 404


@pytest.fixture()
def listed(admin_client):
    """One approval of each kind. The name says what it is."""
    for purpose, spent, closed in (("within", "$10", False), ("near", "$900", False), ("over", "$1,001", False), ("closed over", "$1,002", True)):
        made = approve(admin_client, purpose=purpose, vendor=f"Vendor of {purpose}", account_code=f"code-{purpose[0]}")
        agree(admin_client, "POST", f"{URL}/{made['id']}/invoices", reason="The work could not wait", json=invoice(amount=spent))
        if closed:
            ok(admin_client.patch(f"{URL}/{made['id']}", json={"status": "closed"}))


def test_the_list_is_filtered_searched_and_paged(admin_client, listed):
    assert names(admin_client) == ["over", "near", "within", "closed over"]
    assert names(admin_client, show="open") == ["over", "near", "within"]
    assert names(admin_client, show="near") == ["near"]
    assert names(admin_client, show="over") == ["over"]
    assert names(admin_client, show="closed") == ["closed over"]
    assert names(admin_client, q="code-n vendor") == ["near"]
    page = admin_client.get(URL, params={"limit": 3})
    assert (len(ok(page)), page.headers["X-Has-More"]) == (3, "true")
    last = admin_client.get(URL, params={"limit": 1, "offset": 3})
    assert ([a["purpose"] for a in ok(last)], last.headers["X-Has-More"]) == (["closed over"], "false")


def test_the_spreadsheet_has_what_the_list_shows(admin_client, listed):
    approve(admin_client, purpose="As needed", limit="", no_limit=True)
    res = admin_client.get(f"{URL}.csv", params={"show": "open"})
    rows = {r["Purpose"]: r for r in csv.DictReader(io.StringIO(res.content.decode("utf-8-sig")))}
    assert list(rows) == ["As needed", "over", "near", "within"]
    money = ("Limit", "Spent", "Left", "Over By", "Percent Spent")
    assert [rows["over"][c] for c in money] == ["$1,000.00", "$1,001.00", "$0.00", "$1.00", "100"]
    assert [rows["near"][c] for c in money] == ["$1,000.00", "$900.00", "$100.00", "", "90"]
    assert [rows["As needed"][c] for c in money] == ["No limit set", "$0.00", "", "", ""]
    assert (rows["near"]["Approved"], rows["near"]["Motion or Resolution"], rows["near"]["Status"]) == ("2026-03-10", "Resolution 12", "Open")
    assert len(audits("spending.exported")) == 1


def test_a_restored_backup_has_everything(admin_client):
    made = approve(admin_client, account_code="101", ends_on="2026-04-30")
    agree(admin_client, "POST", f"{URL}/{made['id']}/invoices", reason="Work done before the end", json=invoice(note="First half", permit_number="P-7"))
    ok(admin_client.post(f"{URL}/{made['id']}/decisions", json={"decided_on": "2026-05-12", "reference": "Motion 4", "limit": "1500"}), 201)
    was, archive = read(admin_client, made), download_archive(admin_client)
    assert was["invoices"][0]["permit_number"] == "P-7"
    sql("DELETE FROM spending_approvals")
    ok(restore(admin_client, archive))
    assert read(staff("spending.view"), made) == was  # everyone is signed out by it


def test_more_in_a_month_or_quarter_than_was_approved_asks_first(admin_client):
    approval = approve(admin_client, limit="$30,000.00", month_limit="$250.00", quarter_limit="$600.00", code=" AUTH-GG-01 ")
    assert (approval["code"], approval["month_limit"], approval["quarter_limit"]) == ("AUTH-GG-01", "$250.00", "$600.00")
    assert ", $250.00 a month, $600.00 a quarter" in sql("SELECT summary FROM core_audit_log WHERE action = 'spending.approval_created'")[0]
    add(admin_client, approve(admin_client), "9", "$200.00", invoiced_on="2026-04-30")  # of another approval
    add(admin_client, approval, "1", "$250.00", invoiced_on="2026-04-30")  # exactly the limit
    url = f"{URL}/{approval['id']}/invoices"
    asked = str(question(admin_client.post(url, json=invoice("2", "$0.01", invoiced_on="2026-04-01"))))
    assert "$250.01 is spent in the month of" in asked and "quarter" not in asked
    add(admin_client, approval, "3", "$250.00", invoiced_on="2026-05-01")
    asked = str(question(admin_client.post(url, json=invoice("4", "$100.01", invoiced_on="2026-06-30"))))
    assert "$600.01 is spent in the quarter of" in asked and "the month of" not in asked
    add(admin_client, approval, "5", "$100.01", invoiced_on="2026-07-01")
    late = ok(agree(admin_client, "POST", url, json=invoice("6", "$200.00", invoiced_on="2026-07-02"), reason="A burst pipe"), 201)
    assert late["invoices"][0]["past_reason"] == "A burst pipe"


def test_a_later_decision_changes_the_shorter_limits(admin_client):
    approval = approve(admin_client, month_limit="$250.00")
    later = {"decided_on": "2026-04-14", "reference": "Motion 4", "limit": "$1,000.00", "quarter_limit": "$500.00"}
    changed = ok(admin_client.post(f"{URL}/{approval['id']}/decisions", json=later), 201)
    assert (changed["month_limit"], changed["quarter_limit"]) == ("", "$500.00")
    assert [d["month_limit"] for d in changed["decisions"]] == ["", "$250.00"]
    for field in ("month_limit", "quarter_limit"):
        assert refused(admin_client.post(URL, json={**APPROVAL, field: "-5"}), field)


def test_an_approval_is_found_by_its_code(admin_client, two):
    ok(admin_client.patch(f"{URL}/{two[1]['id']}", json={"code": " AUTH-WTR-02 "}))
    assert [a["id"] for a in ok(admin_client.get(URL, params={"q": "auth-wtr"}))] == [two[1]["id"]]
    assert read(admin_client, two[1])["code"] == "AUTH-WTR-02"


def test_a_council_member_may_be_let_in_to_read(admin_client, two):
    """The permission is not given with the role: the city decides."""
    member = staff("spending.view", role="council_member")
    assert len(ok(member.get(URL))) == 2
    assert member.post(f"{URL}/{two[0]['id']}/invoices", json=invoice("B-1")).status_code == 403
    assert staff(role="council_member").get(URL).status_code == 403
