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

"""Citations."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from app.db import pool
from app.modules.citations.bills import bill_fine

from tests.support.payments import make_bill, ok, post_bill, sql, turn_off
from tests.support.questions import agree


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _days_ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()

def _get_bill(client, bill_id: int) -> dict:
    with pool.connection() as conn:
        ref = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()[0]
    return next(b for b in client.get("/api/payments/bills", params={"q": ref}).json() if b["id"] == bill_id)

def _save_fine(complaint: str, cents: int) -> None:
    with pool.connection() as conn, conn.transaction():
        bill_fine(
            conn, complaint_number=complaint, property_address="1 Elm St", ordinance_section="4-2", fine_cents=cents
        )

def _citation(complaint: str) -> tuple[int, str, list]:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, amount_due_cents, line_items FROM municipal_bills WHERE account_number = %s", (complaint,)
        ).fetchone()

def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    return post_bill(client, body)


def test_citation_contest_uphold_and_dismiss_workflow(admin_client, anon_client):
    # 1. Staff issues a municipal parking citation
    c1_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "reference_number": "CIT-TEST-101",
            "payer_name": "Jordan Driver",
            "payer_email": "jordan@example.com",
            "service_address": "100 Main St",
            "description": "Overnight street parking",
            "amount_due": "50.00",
            "due_date": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert c1_res.status_code == 201, c1_res.text
    c1 = c1_res.json()
    assert c1["bill_type"] == "citation"
    assert c1["payment_status"] == "unpaid"

    # 2. Public lookup finds the citation by reference number
    pub = anon_client.get("/api/payments/bills/public-lookup?q=CIT-TEST-101&verify=driver")
    assert pub.status_code == 200, pub.text
    rows = pub.json()
    assert any(r["reference_number"] == "CIT-TEST-101" for r in rows)

    # 3. Recipient contests the citation online
    contest = anon_client.post(
        "/api/payments/public/bills/contest",
        json={
            "reference_number": "CIT-TEST-101",
            "verify": "driver",
            "reason": "Temporary permit was displayed on dashboard.",
            "contact_email": " jordan@example.com ",
        },
    )
    assert contest.status_code == 200, contest.text

    # Verify dispute_status is now 'contested'
    listed = admin_client.get("/api/payments/bills?bill_type=citation")
    assert listed.status_code == 200, listed.text
    found = next(b for b in listed.json() if b["id"] == c1["id"])
    assert found["dispute_status"] == "contested"
    assert "Temporary permit" in found["dispute_notes"]

    # 4. Hearing officer upholds with reduced fine ($25.00)
    uphold = admin_client.patch(
        f"/api/payments/bills/{c1['id']}",
        json={
            "dispute_status": "upheld",
            "dispute_notes": "Fine reduced to $25 after hearing.",
            "amount_due": "25.00",
        },
    )
    assert uphold.status_code == 200, uphold.text
    u_data = uphold.json()
    assert u_data["dispute_status"] == "upheld"
    assert u_data["amount_due"] == "$25.00"

    # 5. Second citation contested and dismissed/voided
    c2_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "reference_number": "CIT-TEST-102",
            "payer_name": "Sam Resident",
            "description": "Signage obscured",
            "amount_due": "40.00",
            "due_date": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert c2_res.status_code == 201, c2_res.text
    c2_id = c2_res.json()["id"]

    dismiss = agree(admin_client, "PATCH",
        f"/api/payments/bills/{c2_id}",
        json={
            "dispute_status": "dismissed",
            "payment_status": "waived",
            "dispute_notes": "Dismissed — sign was missing.",
        },
    )
    assert dismiss.status_code == 200, dismiss.text
    d_data = dismiss.json()
    assert d_data["dispute_status"] == "dismissed"
    assert d_data["payment_status"] == "waived"


def test_resaving_a_complaint_keeps_late_fees_and_hearing_adjustments(admin_client):
    complaint = f"CMP-{_uid()}"
    _save_fine(complaint, 5000)
    bill_id, amount, _ = _citation(complaint)
    assert amount == 5000
    admin_client.patch(f"/api/payments/bills/{bill_id}", json={"service_address": "2 Elm St"})
    sql("UPDATE municipal_bills SET due_date = %s WHERE id = %s", _days_ago(5), bill_id)
    agree(admin_client, "POST", "/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "10.00"})
    assert _citation(complaint)[1] == 6000

    _save_fine(complaint, 5000)
    assert _citation(complaint)[1] == 6000
    assert _get_bill(admin_client, bill_id)["service_address"] == "2 Elm St"

    _save_fine(complaint, 7500)
    _, amount, items = _citation(complaint)
    assert amount == 8500
    assert [i["amount"] for i in items] == ["$75.00", "$10.00"]

    admin_client.patch(f"/api/payments/bills/{bill_id}", json={"amount_due": "25.00"})
    _save_fine(complaint, 7500)
    assert _citation(complaint)[1] == 2500


def _case_with_fine(admin_client, fine="50") -> tuple[str, str]:
    """A case with a fine: its address for changes, and its number."""
    case = ok(admin_client.post("/api/complaints", json={
        "subject_property_address": "12 Elm St", "subject_person_name": "Vi Olator", "conduct_description": "Tall grass",
        "complainant_name": "Pat Neighbor",
    }))
    url = f"/api/complaints/{case['id']}"
    ok(agree(admin_client, "PATCH", url, json={"citation_amount": fine}))
    return url, case["complaint_number"]


def _billed(complaint: str) -> list[tuple[str, int]]:
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT payment_status, amount_due_cents FROM municipal_bills WHERE account_number = %s ORDER BY id", (complaint,)
        ).fetchall()
    return [tuple(r) for r in rows]


def _fine_on(url: str) -> int | None:
    return sql("SELECT citation_amount_cents FROM complaints WHERE id = %s", url.rsplit("/", 1)[1])[0]


def test_a_case_is_not_saved_when_its_fine_cannot_be_billed(admin_client, monkeypatch):
    url, complaint = _case_with_fine(admin_client)
    saved = _fine_on(url)

    def fail(*_args):
        raise RuntimeError("lock timeout")

    monkeypatch.setattr("app.modules.citations.bills.locked_citation_of_complaint", fail)
    with pytest.raises(RuntimeError, match="lock timeout"):
        admin_client.patch(url, json={"citation_amount": "75"})
    assert _fine_on(url) == saved
    assert _billed(complaint) == [("unpaid", 5000)]


@pytest.mark.parametrize("cleared", ["", "0"])
def test_clearing_a_fine_waives_its_unpaid_bill_and_a_new_fine_is_billed_again(admin_client, cleared):
    url, complaint = _case_with_fine(admin_client)
    ok(admin_client.patch(url, json={"citation_amount": "20"}))
    assert _billed(complaint) == [("unpaid", 2000)]
    ok(agree(admin_client, "PATCH", url, json={"citation_amount": cleared}))
    assert _billed(complaint) == [("waived", 2000)]
    ok(admin_client.patch(url, json={"citation_amount": "30"}))
    assert _billed(complaint) == [("waived", 2000), ("unpaid", 3000)]


@pytest.mark.parametrize("paid,status", [("10.00", "partly paid"), ("50.00", "paid")])
@pytest.mark.parametrize("fine", ["", "20", "75"])
def test_a_fine_with_money_on_its_bill_cannot_be_changed_from_the_case(admin_client, paid, status, fine):
    url, complaint = _case_with_fine(admin_client)
    saved = _fine_on(url)
    bill_id = _citation(complaint)[0]
    ok(admin_client.post(f"/api/payments/bills/{bill_id}/record-payment", json={"payment_amount": paid}))
    res = admin_client.patch(url, json={"citation_amount": fine, "internal_notes": "Lowered"})
    assert res.status_code == 409, res.text
    assert f"is {status}, so the fine cannot be changed here" in res.text
    assert _fine_on(url) == saved
    assert [amount for _, amount in _billed(complaint)] == [5000]
    # The same fine again changes nothing on the bill, so the rest of the case can still be saved.
    ok(admin_client.patch(url, json={"citation_amount": "50", "internal_notes": "Visited"}))


def test_a_fine_whose_bill_staff_waived_can_be_cleared_but_not_changed(admin_client):
    url, complaint = _case_with_fine(admin_client)
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{_citation(complaint)[0]}", json={"payment_status": "waived"}))
    assert admin_client.patch(url, json={"citation_amount": "75"}).status_code == 409
    ok(agree(admin_client, "PATCH", url, json={"citation_amount": ""}))
    assert _billed(complaint) == [("waived", 5000)]


def test_citation_receipt_is_not_a_utility_statement(monkeypatch):
    from app.payments import bill_pdfs as pdf

    monkeypatch.setattr(pdf, "render_utility_statement_pdf", lambda _b: pytest.fail("rendered as a utility statement"))
    bill = {"reference_number": "CIT-1", "bill_type": "citation", "payment_status": "unpaid", "amount_due": "$5.00",
            "statement_meta": {"citation_fine_cents": 500}}
    assert pdf.render_bill_pdf(bill).startswith(b"%PDF")


def test_contested_filter_and_paging_reach_older_bills(admin_client):
    bill = _create_bill(admin_client)
    admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"dispute_status": "contested"})
    newer = _create_bill(admin_client)
    rows = admin_client.get("/api/payments/bills?bill_type=citation&dispute_status=contested").json()
    assert bill["id"] in [b["id"] for b in rows]
    assert {b["dispute_status"] for b in rows} == {"contested"}
    first = admin_client.get("/api/payments/bills?limit=1").json()
    second = admin_client.get("/api/payments/bills?limit=1&offset=1").json()
    assert (first[0]["id"], second[0]["id"]) == (newer["id"], bill["id"])


CONTEST = "/api/payments/public/bills/contest"


def test_only_an_unpaid_citation_can_be_contested_and_only_with_a_reason(admin_client, anon_client):
    def contest(bill, reason="Not my car"):
        return anon_client.post(CONTEST, json={
            "reference_number": bill["reference_number"], "verify": "payer", "reason": reason, "contact_phone": "651-555-0100",
        })

    citation = make_bill(admin_client)
    assert contest(citation, "  ").status_code == 422
    paid = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{paid['id']}/record-payment", json={"payment_amount": "100.00"}))
    for bill in (paid, make_bill(admin_client, bill_type="utility")):
        res = contest(bill)
        assert (res.status_code, res.json()["detail"]) == (404, "Unpaid citation not found")
    answer = ok(contest(citation))
    assert answer["dispute_status"] == "contested"
    assert not {"dispute_notes", "dispute_contact_email", "dispute_contact_phone"} & set(answer)


@pytest.mark.parametrize(("contact", "status", "fields"), [
    ({}, 400, ["contact_email", "contact_phone"]),
    ({"contact_email": "  ", "contact_phone": " "}, 400, ["contact_email", "contact_phone"]),
    ({"contact_email": "not an address"}, 422, ["contact_email"]),
    ({"contact_phone": "call me"}, 422, ["contact_phone"]),
])
def test_a_contest_needs_a_way_to_reply(admin_client, anon_client, contact, status, fields):
    bill = make_bill(admin_client)
    body = {"reference_number": bill["reference_number"], "verify": "payer", "reason": "Not my car", **contact}
    res = anon_client.post(CONTEST, json=body)
    assert res.status_code == status, res.text
    assert [e["loc"] for e in res.json()["detail"]] == [["body", f] for f in fields]
    assert _get_bill(admin_client, bill["id"])["dispute_status"] == ""


def test_the_contact_of_a_contest_is_for_staff_and_opens_nothing(admin_client, anon_client, applicant_client):
    me = ok(applicant_client.get("/api/me"))
    sql("UPDATE users SET email_verified = TRUE WHERE username = %s", me["username"])
    bill = make_bill(admin_client)
    ref = bill["reference_number"]
    ok(anon_client.post(CONTEST, json={
        "reference_number": ref, "verify": "payer", "reason": "Not my car", "contact_email": me["email"], "contact_phone": "651-555-0100",
    }))
    seen = _get_bill(admin_client, bill["id"])
    assert (seen["dispute_contact_email"], seen["dispute_contact_phone"], seen["payer_email"]) == (me["email"], "651-555-0100", "")
    # Whoever typed an address on a contest does not own the bill.
    assert ok(applicant_client.get("/api/payments/bills/public-lookup", params={"q": ref})) == []


def test_staff_are_emailed_about_a_contest(admin_client, anon_client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.mail.send_notification_email", lambda *a, **k: sent.append((a, k["link_path"], k["conn"] is not None)))
    bill = make_bill(admin_client)
    ref = bill["reference_number"]
    ok(anon_client.post(CONTEST, json={
        "reference_number": ref, "verify": "payer", "reason": "Not my car", "contact_email": "pat@example.com", "contact_phone": "651-555-0100",
    }))
    message = ("citations_contested", f"[DocketHall] Citation Contested: {ref}", f"Citation {ref} was contested online.\nReason: Not my car\nReply to: pat@example.com, 651-555-0100")
    assert sent == [(message, f"/app#citations-manage/contests?edit=contest-{bill['id']}", True)]


@pytest.mark.parametrize("off", ["module", "switch"])
def test_nothing_is_contested_online_while_that_is_turned_off(admin_client, anon_client, off):
    ref = make_bill(admin_client)["reference_number"]
    if off == "module":
        turn_off("citations")
    else:
        sql("""UPDATE core_modules SET features = '{"online_contest": false}' WHERE module_id = 'citations'""")
    res = anon_client.post(CONTEST, json={"reference_number": ref, "verify": "payer", "reason": "Not my car"})
    assert (res.status_code, res.json()["detail"]) == (404, 'Feature "online_contest" in "citations" is disabled')


def test_a_fine_is_billed_even_while_citations_are_turned_off(admin_client):
    turn_off("citations")
    complaint = f"CMP-{_uid()}"
    _save_fine(complaint, 5000)
    bill = sql("SELECT * FROM municipal_bills WHERE account_number = %s", complaint)
    assert (bill["bill_type"], bill["amount_due_cents"], bill["payment_status"], bill["due_date"]) == ("citation", 5000, "unpaid", "")
    assert (bill["service_address"], bill["description"], bill["created_by"]) == ("1 Elm St", "Code Enforcement Citation (4-2)", "system")
    assert bill["line_items"] == [{"label": "Code Enforcement Citation (4-2)", "amount": "$50.00"}]
    assert bill["statement_meta"] == {"citation_fine_cents": 5000}


def test_a_fine_on_a_code_case_is_billed_to_the_person_named_on_it(admin_client):
    case = ok(admin_client.post("/api/complaints", json={
        "subject_property_address": "12 Elm St", "subject_person_name": "Vi Olator", "conduct_description": "Tall grass",
        "complainant_name": "Pat Neighbor",
    }))
    ok(admin_client.patch(f"/api/complaints/{case['id']}", json={"citation_amount": "50"}))
    bill = sql("SELECT payer_name, service_address FROM municipal_bills WHERE account_number = %s", case["complaint_number"])
    assert tuple(bill) == ("Vi Olator", "12 Elm St")


def test_a_long_decision_is_saved_whole_under_the_residents_reason(admin_client):
    citation = admin_client.post("/api/payments/bills", json={
        "bill_type": "citation", "reference_number": "CIT-LONG-1", "payer_name": "Sam Roe", "description": "Noise", "amount_due": "50.00"}).json()
    record = f"Resident: {'r' * 2000}\nDecision: ".ljust(5000, "d")
    url = f"/api/payments/bills/{citation['id']}"
    saved = admin_client.patch(url, json={"dispute_status": "upheld", "dispute_notes": record})
    assert (saved.status_code, saved.json()["dispute_notes"]) == (200, record)
    assert admin_client.patch(url, json={"dispute_notes": record + "d"}).status_code == 422


def test_a_zero_fine_makes_no_bill_where_there_was_none():
    number = f"CMP-{_uid()}"
    _save_fine(number, 0)
    assert sql("SELECT count(*) FROM municipal_bills WHERE account_number = %s", number)[0] == 0
