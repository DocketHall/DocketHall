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

"""The claims of a CTAS report: how it is read, and what it is compared with."""
import pytest

from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

URL = "/api/spending/claims"
HEADINGS = ((35, "Date"), (66, "Vendor"), (156, "Description"), (276, "Claim #"), (348, "Check #"), (429, "Approved"), (555, "Total"), (582, "Account #"), (762, "Detail"))
PAVING = ("10/01/2026", "Example Paving", "Patch Oak", "58635*", "34290", "Yes", "$1,200.00", "100-43160-380", "$1,000.00")
MORE = ("", "of Oakdale", "and Elm", "", "", "", "", "100-43160-381", "$200.00")
CREDIT = ("10/05/2026", "Power Co", "Refund", "58640", "", "No", "($20.50)", "100-43160-380", "($20.50)")
VOID = ("10/06/2026", "Bank", "***VOID$49.00***Fee", "58641*", "34251", "Yes", "$0.00", "100-41501-437", "$49.00")


def report(*lines, total="$1,228.50", title="Claims History", before=0) -> bytes:
    """A report with each line of cells where CTAS puts them, after some other pages."""
    import pymupdf

    with pymupdf.open() as pdf:
        for _ in range(before):
            pdf.new_page(width=792, height=612).insert_text((72, 72), "Agenda of the meeting")
        page = pdf.new_page(width=792, height=612)
        page.insert_text((384, 42), title, fontsize=8)
        for left, text in HEADINGS:
            page.insert_text((left, 90), text, fontsize=7)
        for row, cells in enumerate(lines):
            for (left, _), text in zip(((18, ""), (66, ""), (156, ""), (278, ""), (351, ""), (425, ""), (540, ""), (582, ""), (745, "")), cells, strict=True):
                if text:
                    page.insert_text((left, 110 + 12 * row), text, fontsize=7)
        if total:
            page.insert_text((18, 500), "Total For Selected Claims", fontsize=7)
            page.insert_text((740, 500), total, fontsize=7)
        return pdf.tobytes()


def send(client, data):
    return client.post(f"{URL}/import", files={"file": ("october.pdf", data, "application/pdf")})


def listed(client, **params):
    return ok(client.get(URL, params=params))


@pytest.fixture()
def october(admin_client):
    sql("DELETE FROM spending_claims")
    return ok(send(admin_client, report(PAVING, MORE, CREDIT, VOID, before=2)))


def approval(client, limit="$5,000.00"):
    return ok(client.post("/api/spending/approvals", json={
        "purpose": "Patch streets", "vendor": "Example Paving", "decided_on": "2026-03-10", "reference": "Motion", "limit": limit}), 201)


def test_a_report_in_a_packet_is_read(admin_client, october):
    assert october == {"added": 3, "changed": 0, "unchanged": 0, "total": "$1,179.50", "first_on": "2026-10-01", "last_on": "2026-10-06", "counted_differently": []}
    void, credit, paving = listed(admin_client)
    assert (paving["number"], paving["vendor"], paving["description"], paving["check_number"]) == ("58635", "Example Paving of Oakdale", "Patch Oak and Elm", "34290")
    assert paving["accounts"] == [{"code": "100-43160-380", "amount": "$1,000.00"}, {"code": "100-43160-381", "amount": "$200.00"}]
    assert (credit["amount"], credit["approved"], credit["voided"]) == ("-$20.50", False, False)
    assert (void["voided"], void["accounts"], void["amount"]) == (True, [], "$0.00")
    assert audits("spending.claims_imported")


@pytest.mark.parametrize(("data", "words"), [
    (report(PAVING, MORE, total="$1,200.01"), "the report prints $1,200.01"),
    (report(PAVING, total="$1,200.00"), "Claim 58635 is $1,200.00, but its accounts"),
    (report(PAVING, MORE, total=""), "with its total, is missing"),
    (report(("10/01/2026", "Bank", "Fee", "", "", "Yes", "$5.00", "", ""), total="$5.00"), "has no number"),
    (report(PAVING, MORE, title="Receipts Register"), "not a Claims History report"),
    (report(PAVING, MORE, PAVING, MORE, total="$2,400.00"), "more than once: 58635"),
])
def test_a_report_that_does_not_add_up_changes_nothing(admin_client, data, words):
    sql("DELETE FROM spending_claims")
    refused = send(admin_client, data)
    assert refused.status_code == 400 and words in refused.text
    assert listed(admin_client) == []


def test_importing_it_again_brings_it_up_to_date(admin_client, october):
    again = ok(send(admin_client, report(PAVING, MORE, ("10/05/2026", "Power Co", "Refund", "58640", "34299", "Yes", "($20.50)", "100-43160-380", "($20.50)"), total="$1,179.50")))
    assert (again["added"], again["changed"], again["unchanged"]) == (0, 1, 1)
    assert [(c["check_number"], c["approved"]) for c in listed(admin_client, q="refund")] == [("34299", True)]


def test_a_claim_counts_toward_an_approval_once(admin_client, october):
    paving = listed(admin_client, q="58635")[0]
    assert [c["number"] for c in listed(admin_client, show="not_counted")] == ["58635"]  # not the credit, nor the voided one
    streets = approval(admin_client)
    counted = ok(admin_client.post(f"{URL}/{paving['id']}/count", json={"approval_id": streets["id"]}), 201)
    assert (counted["spent"], counted["invoices"][0]["number"], counted["invoices"][0]["invoiced_on"]) == ("$1,200.00", "Claim 58635", "2026-10-01")
    assert {c["number"]: c["approval_purpose"] for c in listed(admin_client) if c["approval_id"]} == {"58635": "Patch streets"}  # and no other claim
    assert [c["number"] for c in listed(admin_client, show="not_counted")] == []
    assert admin_client.post(f"{URL}/{paving['id']}/count", json={"approval_id": streets["id"]}).status_code == 409
    more = ok(send(admin_client, report((*PAVING[:6], "$1,300.00", PAVING[7], "$1,100.00"), MORE, total="$1,300.00")))
    assert more["counted_differently"] == ["58635"]
    ok(agree(admin_client, "DELETE", f"/api/spending/approvals/{streets['id']}/invoices/{counted['invoices'][0]['id']}"))
    assert listed(admin_client, q="58635")[0]["approval_id"] is None


def test_a_claim_past_the_limit_asks_first_and_a_credit_does_not_count(admin_client, october):
    small = approval(admin_client, "$1,000.00")
    void, credit, paving = listed(admin_client)
    asked = admin_client.post(f"{URL}/{paving['id']}/count", json={"approval_id": small["id"]})
    assert "$200.00 more than was approved" in str(question(asked))
    assert listed(admin_client, q="58635")[0]["approval_id"] is None
    for nothing_spent in (credit, void):
        assert admin_client.post(f"{URL}/{nothing_spent['id']}/count", json={"approval_id": small["id"]}).status_code == 400
    assert admin_client.post(f"{URL}/999999/count", json={"approval_id": small["id"]}).status_code == 404


def test_one_bill_that_may_have_been_entered_twice_is_pointed_out(admin_client):
    sql("DELETE FROM spending_claims")

    def bill(day, number, vendor="Pat Lee", amount="$31.15"):
        return (day, vendor, "Software", number, "34303", "Yes", amount, "100-41955-200", amount)

    ok(send(admin_client, report(
        bill("10/01/2026", "1"), bill("10/26/2026", "2", "PAT LEE"), bill("11/20/2026", "3", "Sam Ito"), bill("11/21/2026", "4"), bill("10/02/2026", "5", amount="$31.16"),
        total="$155.76")))
    assert {c["number"]: c["alike"] for c in listed(admin_client, show="look")} == {"1": ["2"], "2": ["1"]}


def test_who_may_see_and_import_claims(anon_client, api_client, october):
    viewer = staff("spending.view")
    assert len(listed(viewer)) == 3
    assert send(viewer, report(PAVING, MORE)).status_code == 403
    assert anon_client.get(URL).status_code == 401 and staff("agendas.manage").get(URL).status_code == 403
