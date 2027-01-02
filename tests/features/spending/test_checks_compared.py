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

"""The register of payments: how it is read, and what is found when it is compared with the claims."""
import pytest

from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql

URL = "/api/spending/payments"
LEFT = (18, 72, 222, 282, 423, 444, 606, 735)
HEADINGS = ((34, "Date"), (72, "Vendor"), (222, "Check #"), (282, "Description"), (418, "Void"), (444, "Account Name"), (606, "F-A-O-P"), (764, "Total"))


def pay(number, amount, day="10/05/2026", vendor="Example Paving", void="N"):
    return (day, vendor, number, "Work", void, "Streets", "100-43160-380-", f"$ {amount}")


def more(amount):
    """A further account of the payment above it."""
    return ("", "and Sons", "", "on Oak", "", "Parks", "100-45207-121-", f"$ {amount}")


def total(number, amount):
    return ("", "Total For Check", number, "", "", "", "", f"$ {amount}")


def register(*lines, printed, more_on_page_two=()) -> bytes:
    """A register as CTAS writes it: only the first page has the title, and both have the headings."""
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page(width=792, height=612).insert_text((72, 72), "Agenda of the meeting")
        for title, rows in (("Disbursements Register", lines), ("", more_on_page_two)):
            page = pdf.new_page(width=792, height=612)
            if title:
                page.insert_text((352, 40), title, fontsize=7)
            for left, text in HEADINGS:
                page.insert_text((left, 90), text, fontsize=6)
            for row, cells in enumerate(rows):
                for left, text in zip(LEFT, cells, strict=True):
                    if text:
                        page.insert_text((left, 110 + 12 * row), text, fontsize=6)
        if printed:
            page.insert_text((18, 500), "Total For Selected Checks", fontsize=6)
            page.insert_text((735, 500), f"$ {printed}", fontsize=6)
        page.insert_text((18, 580), "Report Version: 03/31/2015", fontsize=6)
        return pdf.tobytes()


def send(client, data):
    return client.post(f"{URL}/import", files={"file": ("register.pdf", data, "application/pdf")})


def compared(client, **params):
    return ok(client.get(f"{URL}/compared", params=params))


def claim(number, check, cents, day="2026-10-05"):
    sql("INSERT INTO spending_claims (number, claimed_on, vendor, check_number, approved, amount_cents) VALUES (%s, %s, 'Example Paving', %s, TRUE, %s)",
        number, day, check, cents)


@pytest.fixture(autouse=True)
def empty(admin_client):
    sql("DELETE FROM spending_claims")
    sql("DELETE FROM spending_payments")


def test_a_register_on_two_pages_is_read(admin_client):
    done = ok(send(admin_client, register(
        pay("301*", "1,000.00"), more("200.50"), total("301", "1,200.50"), pay("302*", "-", void="Y"), total("302", "-"),
        printed="1,179.50", more_on_page_two=(pay("303*", "(21.00)", "10/07/2026"), total("303", "(21.00)")))))
    assert done == {"added": 3, "changed": 0, "unchanged": 0, "total": "$1,179.50", "first_on": "2026-10-05", "last_on": "2026-10-07"}
    rows = compared(admin_client)["without_claim"]
    assert [(r["number"], r["vendor"], r["description"], r["amount"]) for r in rows] == [
        ("301", "Example Paving and Sons", "Work on Oak", "$1,200.50"), ("303", "Example Paving", "Work", "-$21.00")]
    assert sql("SELECT accounts FROM spending_payments WHERE number = '301'") == (
        [{"code": "100-43160-380", "cents": 100000}, {"code": "100-45207-121", "cents": 20050}],)
    assert sql("SELECT voided FROM spending_payments WHERE number = '302'") == (True,)
    assert audits("spending.payments_imported")


@pytest.mark.parametrize(("data", "words"), [
    (register(pay("301", "5.00"), total("301", "6.00"), printed="5.00"), "Check 301 adds up to $5.00, but the report prints $6.00"),
    (register(pay("301", "5.00"), total("301", "5.00"), printed="5.01"), "the report prints $5.01"),
    (register(pay("301", "5.00"), total("301", "5.00"), printed=""), "with its total, is missing"),
    (register(printed="0.00"), "not a Disbursements Register report"),
])
def test_a_register_that_does_not_add_up_changes_nothing(admin_client, data, words):
    refused = send(admin_client, data)
    assert refused.status_code == 400 and words in refused.text
    assert compared(admin_client)["months"] == []


def test_importing_it_again_shows_a_check_that_was_voided(admin_client):
    before, after = (register(pay("301", amount, void=void), total("301", amount), pay("302", "5.00"), total("302", "5.00"), printed=printed)
                     for amount, void, printed in (("29.40", "N", "34.40"), ("-", "Y", "5.00")))
    claim("58", "301", 1400)
    claim("59", "301", 1540)
    claim("60", "302", 500)
    ok(send(admin_client, before))
    assert compared(admin_client)["different"] == []  # two claims, one check
    again = ok(send(admin_client, after))
    assert (again["added"], again["changed"], again["unchanged"]) == (0, 1, 1)
    assert compared(admin_client)["different"] == [
        {"number": "301", "vendor": "Example Paving", "voided": True, "paid": "$0.00", "claimed": "$29.40", "claims": ["58", "59"]}]


def test_electronic_payments_may_share_a_number(admin_client):
    """One number on two days, and twice on one day."""
    data = register(pay("EFT1", "5.00"), total("EFT1", "5.00"), pay("eft1", "6.00"), total("eft1", "6.00"), pay("eft1", "7.00", "10/20/2026"), total("eft1", "7.00"), printed="18.00")
    assert ok(send(admin_client, data))["added"] == 2
    assert ok(send(admin_client, data))["unchanged"] == 2
    claim("60", "EFT1", 1800)
    found = compared(admin_client)
    assert found["different"] == [] and found["without_claim"] == [] and found["unpaid"] == []


def test_each_month_has_its_own_differences(admin_client):
    ok(send(admin_client, register(pay("300", "5.00", "09/28/2026"), total("300", "5.00"), pay("302", "5.00"), total("302", "5.00"), pay("306", "5.00"), total("306", "5.00"),
                                   pay("500", "5.00"), total("500", "5.00"), printed="20.00")))
    claim("60", "", 700)
    claim("61", "777", 800)
    claim("62", "778", 900, "2026-08-01")
    october = compared(admin_client)
    assert (october["months"], october["month"], october["paid"], october["claimed"]) == (["2026-10", "2026-09"], "2026-10", "$15.00", "$15.00")
    assert october["missing"] == ["301", "303 to 305"]  # 500 is another book of checks
    assert [c["number"] for c in october["unpaid"]] == ["60", "61"]
    september = compared(admin_client, month="2026-09")
    assert september["missing"] == [] and [p["number"] for p in september["without_claim"]] == ["300"]
    assert compared(admin_client, month="2026-08")["unpaid"] == []  # its register was not imported
    assert admin_client.get(f"{URL}/compared", params={"month": "2026-13"}).status_code == 422


@pytest.mark.parametrize(("step", "missing"), [(101, ["301 to 400"]), (102, [])])
def test_a_long_step_is_not_called_missing(admin_client, step, missing):
    ok(send(admin_client, register(pay("300", "5.00"), total("300", "5.00"), pay(str(300 + step), "5.00"), total(str(300 + step), "5.00"), printed="10.00")))
    assert compared(admin_client)["missing"] == missing


def test_who_may_see_and_import_payments(anon_client, api_client):
    viewer = staff("spending.view")
    assert compared(viewer)["months"] == []
    assert send(viewer, register(pay("301", "5.00"), total("301", "5.00"), printed="5.00")).status_code == 403
    assert anon_client.get(f"{URL}/compared").status_code == 401
