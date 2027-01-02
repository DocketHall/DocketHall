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

"""Consultants' costs are charged to a permit's escrow, and the applicant owes what it does not cover."""

import pytest

from tests.support.days import day
from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import pdf_text, set_status, sign_up
from tests.support.questions import agree, question


def line(kind, cents, status="unpaid"):
    return {"entry_type": kind, "amount_cents": cents, "status": status}


def totals(*lines):
    from app.modules.permits.fees.totals import compute_permit_ledger_cents

    return compute_permit_ledger_cents(lines)


DEPOSIT, COST, RELEASE, FEE, PAID, REFUND, WAIVER = (
    "escrow_deposit", "escrow_charge", "escrow_refund", "fee", "payment", "refund", "waiver",
)


@pytest.mark.parametrize(("lines", "held", "above", "above_due", "balance", "overpaid"), [
    # Within the escrow, to the cent, and one cent past it.
    ([(DEPOSIT, 500), (COST, 200)], 300, 0, 0, 0, 0),
    ([(DEPOSIT, 500), (COST, 200), (COST, 300)], 0, 0, 0, 0, 0),
    ([(DEPOSIT, 500), (COST, 501)], 0, 1, 1, 1, 0),
    ([(COST, 200)], 0, 200, 200, 200, 0),
    # Escrow that was given back no longer covers anything.
    ([(DEPOSIT, 500), (RELEASE, 400), (COST, 300)], 0, 200, 200, 200, 0),
    # Payments go to the fees first, also one from before the cost.
    ([(FEE, 100), (COST, 300), (PAID, 100)], 0, 300, 300, 300, 0),
    ([(FEE, 100), (PAID, 100), (COST, 300)], 0, 300, 300, 300, 0),
    ([(FEE, 100), (COST, 300), (PAID, 250)], 0, 300, 150, 150, 0),
    ([(FEE, 100), (COST, 300), (PAID, 50)], 0, 300, 300, 350, 0),
    ([(FEE, 100), (COST, 300), (PAID, 410)], 0, 300, 0, 0, 10),
    # A later deposit pays what is still unpaid of the costs, and the rest is held.
    ([(COST, 300), (DEPOSIT, 1000)], 700, 0, 0, 0, 0),
    ([(COST, 300), (DEPOSIT, 100)], 0, 200, 200, 200, 0),
    ([(COST, 300), (PAID, 100), (DEPOSIT, 1000)], 800, 100, 0, 0, 0),
    # Costs that were paid as a balance are not taken from a later deposit, and a later fee is not either.
    ([(COST, 300), (PAID, 300), (DEPOSIT, 1000)], 1000, 300, 0, 0, 0),
    ([(COST, 300), (PAID, 300), (DEPOSIT, 1000), (FEE, 50)], 1000, 300, 50, 50, 0),
    ([(FEE, 100), (COST, 300), (DEPOSIT, 1000)], 700, 0, 0, 100, 0),
    # A refund makes them owed again, and a waiver forgives them.
    ([(COST, 300), (PAID, 300), (REFUND, 120)], 0, 300, 120, 120, 0),
    ([(FEE, 100), (COST, 300), (WAIVER, 400)], 0, 300, 0, 0, 0),
    ([(FEE, 100), (COST, 300), (WAIVER, 350)], 0, 300, 50, 50, 0),
    ([(COST, 300), (WAIVER, 300), (DEPOSIT, 1000)], 1000, 300, 0, 0, 0),
    ([(FEE, 100), (COST, 300), (WAIVER, 50), (PAID, 400)], 0, 300, 0, 0, 50),
    # A release from before costs could be charged, of more than was deposited, is not billed to anybody.
    ([(DEPOSIT, 100), (RELEASE, 150)], 0, 0, 0, 0, 0),
    ([(DEPOSIT, 100), (RELEASE, 150), (COST, 30)], 0, 30, 30, 30, 0),
])
def test_what_the_escrow_covers_and_what_the_applicant_owes(lines, held, above, above_due, balance, overpaid):
    found = totals(*(line(kind, cents) for kind, cents in lines))
    assert (
        found["escrow_held_cents"], found["escrow_shortfall_cents"], found["escrow_shortfall_due_cents"],
        found["balance_due_cents"], found["overpaid_cents"],
    ) == (held, above, above_due, balance, overpaid)
    assert found["escrow_charged_cents"] == sum(cents for kind, cents in lines if kind == COST)
    assert found["fees_assessed_cents"] == sum(cents for kind, cents in lines if kind == FEE)


def test_a_quoted_fee_counts_before_the_costs():
    from app.modules.permits.fees.totals import permit_fee_totals

    permit = {"status": "issued", "fee_amount_cents": 100, "payment_status": "unpaid"}
    found = permit_fee_totals(permit, [line(COST, 300), line(PAID, 100), line(DEPOSIT, 1000)])
    assert (found["escrow_held_cents"], found["escrow_shortfall_cents"], found["balance_due_cents"]) == (700, 0, 0)


# ------------------------------------------------------------------ recording them


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.fixture()
def applicant(api_app, sent):  # mail is caught before anybody signs up
    return sign_up(api_app)


@pytest.fixture()
def permit(admin_client, applicant, sent):
    """Issued, with its fee of $100 paid."""
    made = make_permit(admin_client, applicant)
    add(admin_client, made, PAID, 100)
    set_status(made, "issued")
    sent.clear()
    return made


def url(permit):
    return f"/api/permits/{permit['id']}"


def enter(client, permit, kind, dollars, **more):
    return agree(client, "POST", f"{url(permit)}/fees", json={"entry_type": kind, "description": kind, "amount_dollars": dollars, **more})


def add(client, permit, kind, dollars, **more):
    return ok(enter(client, permit, kind, dollars, **more), 201)


def summary(client, permit):
    return ok(client.get(url(permit)))["fee_summary"]


def stored(permit):
    return sql("SELECT fee_amount_cents, payment_status FROM permits WHERE id = %s", permit["id"])


def test_an_invoice_is_kept_with_its_number_date_and_kind_of_work(admin_client, applicant, permit):
    add(admin_client, permit, DEPOSIT, 1000)
    invoice = {"category": "engineer", "invoice_ref": " 2026-118 ", "invoice_date": day(-3), "status": "paid"}
    entry = add(admin_client, permit, COST, 250, **invoice)["fee_entries"][-1]
    wanted = {"category": "engineer", "invoice_ref": "2026-118", "invoice_date": day(-3), "status": "unpaid", "paid_at": None, "amount_cents": 25000}
    assert {name: entry[name] for name in wanted} == wanted
    assert ok(applicant.get(url(permit)))["fee_entries"][-1]["invoice_ref"] == "2026-118"
    assert add(admin_client, permit, COST, 1)["fee_entries"][-1]["invoice_date"] is None
    assert enter(admin_client, permit, COST, 1, invoice_date="soon").status_code == 400
    text = pdf_text(admin_client.get(f"{url(permit)}/receipt").content)
    assert "(invoice2026-118)" in text and "ConsultantCostsCharged$251.00" in text and "CurrentEscrowHeld$749.00" in text
    assert "AboveEscrow" not in text
    assert sql("SELECT COUNT(*) FROM core_audit_log WHERE action = 'permits.fee_escrow_charge'")[0] == 2


def test_a_cost_within_the_escrow_is_reported_and_not_billed(admin_client, applicant, permit, sent):
    add(admin_client, permit, DEPOSIT, 1000)
    sent.clear()
    body = {"entry_type": COST, "description": "Engineer", "amount_dollars": 1000}
    after = ok(admin_client.post(f"{url(permit)}/fees", json=body), 201)["fee_summary"]  # asks nothing
    assert (after["escrow_held_cents"], after["balance_due_cents"]) == (0, 0)
    assert stored(permit) == (10000, "paid")
    mail, = to(sent, applicant.user["email"])
    assert "Consultant Cost Charged to Escrow" in mail["subject"]
    for part in ("charged $1,000.00 of consultant costs", "Balance due now: $0.00.", "Escrow the city holds now: $0.00."):
        assert part in mail["body"]


def test_a_covered_cost_is_not_billed_because_a_fee_is_unpaid(admin_client, applicant, permit, sent):
    add(admin_client, permit, DEPOSIT, 100)
    add(admin_client, permit, FEE, 40)
    sent.clear()
    add(admin_client, permit, COST, 60)
    mail, = to(sent, applicant.user["email"])
    assert "Consultant Cost Charged" in mail["subject"] and "Balance due now: $40.00." in mail["body"]


def test_waiving_every_fee_does_not_mark_it_paid(admin_client, applicant):
    permit = make_permit(admin_client, applicant)
    add(admin_client, permit, COST, 20)
    after = add(admin_client, permit, WAIVER, 120)
    assert after["payment_status"] == "waived"
    assert [e["status"] for e in after["fee_entries"] if e["entry_type"] == FEE] == ["unpaid"]


def test_a_cost_above_the_escrow_is_asked_about_and_billed_once(admin_client, applicant, permit, sent):
    add(admin_client, permit, DEPOSIT, 100)
    sent.clear()
    body = {"entry_type": COST, "description": "Engineer", "amount_dollars": 350.25}
    asked = question(admin_client.post(f"{url(permit)}/fees", json=body))
    assert "$100.00 in escrow. The other $250.25" in " ".join(asked["because"])
    assert sent == [] and summary(admin_client, permit)["escrow_charged_cents"] == 0

    after = add(admin_client, permit, COST, 350.25)
    assert after["fee_summary"]["balance_due_cents"] == 25025
    assert stored(permit) == (10000, "unpaid")  # the fee itself did not change
    assert [e["status"] for e in after["fee_entries"] if e["entry_type"] == FEE] == ["paid"]
    mail, = to(sent, applicant.user["email"])
    assert mail["subject"].startswith("[DocketHall] Payment Request") and "$250.25" in mail["subject"]
    assert "includes $250.25 of consultant costs that the escrow deposit does not cover" in mail["body"]
    assert "ConsultantCostsAboveEscrow$250.25" in pdf_text(applicant.get(f"{url(permit)}/receipt").content)

    paid = add(admin_client, permit, PAID, 250.25)
    assert (paid["fee_summary"]["balance_due_cents"], paid["fee_summary"]["overpaid_cents"]) == (0, 0)
    assert (stored(permit), paid["payment_text"]) == ((10000, "paid"), "Paid")


def test_a_fee_alone_is_still_billed_as_a_fee(admin_client, applicant, permit, sent):
    add(admin_client, permit, FEE, 40)
    mail, = to(sent, applicant.user["email"])
    assert "A fee of $40.00 has been assessed" in mail["body"] and "consultant" not in mail["body"]


def test_a_permit_without_a_fee_can_owe_and_pay_costs(admin_client, applicant, sent):
    permit = make_permit(admin_client, applicant, fee="")
    add(admin_client, permit, COST, 80)
    assert (stored(permit), summary(admin_client, permit)["balance_due_cents"]) == ((0, "unpaid"), 8000)
    add(admin_client, permit, PAID, 30)
    assert stored(permit) == (0, "unpaid")
    add(admin_client, permit, WAIVER, 50)
    assert (stored(permit), summary(admin_client, permit)["balance_due_cents"]) == ((0, "paid"), 0)
    assert enter(admin_client, permit, WAIVER, 1).status_code == 400


def test_a_fee_line_owes_only_its_own_amount_beside_the_costs(admin_client, applicant):
    permit = make_permit(admin_client, applicant)
    add(admin_client, permit, COST, 300)
    after = add(admin_client, permit, PAID, 60)
    fee = next(e for e in after["fee_entries"] if e["entry_type"] == FEE)
    assert (fee["status"], fee["owed_cents"]) == ("unpaid", 4000)
    mark = {"status": "paid", "amount_paid_dollars": 40.01}
    assert admin_client.patch(f"{url(permit)}/fees/{fee['id']}", json=mark).status_code == 400
    after = add(admin_client, permit, PAID, 40)
    fee = next(e for e in after["fee_entries"] if e["entry_type"] == FEE)
    assert (fee["status"], fee["owed_cents"]) == ("paid", 0)
    assert (after["payment_status"], after["fee_summary"]["escrow_shortfall_due_cents"]) == ("unpaid", 30000)


def test_escrow_that_is_required_is_not_asked_for_twice(admin_client, permit):
    sql("UPDATE permits SET escrow_required_cents = 50000 WHERE id = %s", permit["id"])
    add(admin_client, permit, COST, 200)
    due = summary(admin_client, permit)
    assert (due["balance_due_cents"], due["escrow_due_cents"]) == (20000, 30000)
    add(admin_client, permit, PAID, 200)
    after = add(admin_client, permit, DEPOSIT, 300)["fee_summary"]
    assert (after["balance_due_cents"], after["escrow_due_cents"], after["escrow_held_cents"]) == (0, 0, 30000)


# ------------------------------------------------------------------ what they hold


def test_escrow_is_released_only_up_to_what_the_costs_left(admin_client, permit):
    add(admin_client, permit, DEPOSIT, 500)
    cost = add(admin_client, permit, COST, 200)["fee_entries"][-1]
    refused = enter(admin_client, permit, RELEASE, 300.01)
    assert refused.status_code == 400 and "$0.01 more than is left after the consultant costs" in refused.json()["detail"]
    add(admin_client, permit, RELEASE, 300)
    raised = agree(admin_client, "PATCH", f"{url(permit)}/fees/{cost['id']}", json={"amount_dollars": 201})
    assert raised.status_code == 400 and "$1.00 more" in raised.json()["detail"]
    lowered = ok(agree(admin_client, "PATCH", f"{url(permit)}/fees/{cost['id']}", json={"amount_dollars": 150}))
    assert lowered["fee_summary"]["escrow_held_cents"] == 5000


def test_escrow_is_not_released_while_costs_are_unpaid(admin_client, permit):
    add(admin_client, permit, COST, 50)
    add(admin_client, permit, PAID, 50)
    add(admin_client, permit, DEPOSIT, 500)
    add(admin_client, permit, REFUND, 20)
    refused = enter(admin_client, permit, RELEASE, 10)
    assert refused.status_code == 400 and "unpaid consultant costs of $20.00" in refused.json()["detail"]
    add(admin_client, permit, PAID, 20)
    assert add(admin_client, permit, RELEASE, 500)["fee_summary"]["escrow_held_cents"] == 0


def test_unpaid_costs_hold_the_certificate_until_they_are_paid(admin_client, applicant, permit):
    paper = f"{url(permit)}/certificate-of-occupancy"
    ok(admin_client.post(f"{url(permit)}/inspections", json={"inspection_type": "Final", "result": "passed"}), 201)
    add(admin_client, permit, COST, 75)
    seen = ok(applicant.get(url(permit)))
    assert seen["certificate_of_occupancy"] == "costs_unpaid"
    assert seen["what_next"] == "Pay the $75.00 that is due. The city then closes the permit."
    for reader in (admin_client, applicant):
        refused = reader.get(paper)
        assert refused.status_code == 400 and "Consultant costs of $75.00 are unpaid" in refused.json()["detail"]
    assert agree(admin_client, "POST", paper, reason="Anyway").status_code == 400
    add(admin_client, permit, PAID, 75)
    assert ok(applicant.get(url(permit)))["certificate_of_occupancy"] == "passed"
    assert applicant.get(paper).status_code == 200


def test_the_applicant_is_told_to_pay_the_costs_whatever_else_is_left(admin_client, applicant, permit):
    def told():
        return ok(applicant.get(url(permit)))["what_next"]

    work = "Do the work, and ask for its inspections on the Inspections tab."
    add(admin_client, permit, DEPOSIT, 50)
    add(admin_client, permit, COST, 50)
    assert told() == work
    add(admin_client, permit, COST, 75)
    assert told() == f"Pay the $75.00 that is due. {work}"
    sql("UPDATE permit_types SET requires_as_built = TRUE WHERE id = (SELECT permit_type_id FROM permits WHERE id = %s) RETURNING id", permit["id"])
    sql("UPDATE permits SET as_built_status = 'pending_submission' WHERE id = %s RETURNING id", permit["id"])
    assert told().startswith("Pay the $75.00 that is due. When the work is done, add your as-built drawing")
    add(admin_client, permit, PAID, 75)
    assert told().startswith("When the work is done")


def test_a_license_holder_is_told_to_pay_the_costs(admin_client, applicant, permit):
    sql("UPDATE permits SET permit_kind = 'annual_license' WHERE id = %s RETURNING id", permit["id"])
    add(admin_client, permit, COST, 0.01)
    assert ok(applicant.get(url(permit)))["what_next"] == "Pay the $0.01 that is due."


def test_an_unpaid_fee_alone_does_not_hold_the_certificate(admin_client, permit):
    ok(admin_client.post(f"{url(permit)}/inspections", json={"inspection_type": "Final", "result": "passed"}), 201)
    add(admin_client, permit, FEE, 75)
    assert ok(admin_client.get(url(permit)))["certificate_of_occupancy"] == "passed"


def test_a_certificate_given_with_a_reason_waits_for_the_costs_too(admin_client, permit):
    ok(agree(admin_client, "POST", f"{url(permit)}/certificate-of-occupancy", reason="Temporary use"))
    assert ok(admin_client.get(url(permit)))["certificate_of_occupancy"] == "override"
    add(admin_client, permit, COST, 75)
    assert ok(admin_client.get(url(permit)))["certificate_of_occupancy"] == "costs_unpaid"


def test_closing_names_the_unpaid_costs(admin_client, permit):
    ok(admin_client.post(f"{url(permit)}/inspections", json={"inspection_type": "Final", "result": "passed"}), 201)
    add(admin_client, permit, FEE, 10)
    add(admin_client, permit, COST, 75)
    held = question(admin_client.patch(url(permit), json={"status": "closed"}))["because"]
    assert "A balance of $85.00 is unpaid, of which $75.00 is consultant costs that the escrow does not cover." in held
    add(admin_client, permit, PAID, 85)
    assert ok(admin_client.patch(url(permit), json={"status": "closed"}))["status"] == "closed"


# ------------------------------------------------------------------ finished permits


def test_a_late_invoice_is_billed_on_a_closed_permit_and_its_certificate_stays(admin_client, applicant, permit, sent):
    add(admin_client, permit, DEPOSIT, 50)
    ok(admin_client.post(f"{url(permit)}/inspections", json={"inspection_type": "Final", "result": "passed"}), 201)
    set_status(permit, "closed")
    sent.clear()
    after = add(admin_client, permit, COST, 80)
    assert (after["status"], after["fee_summary"]["balance_due_cents"]) == ("closed", 3000)
    assert after["certificate_of_occupancy"] == "passed"
    assert to(sent, applicant.user["email"])[0]["subject"].startswith("[DocketHall] Payment Request")


def test_a_late_invoice_on_a_denied_permit_uses_the_escrow_and_bills_nothing(admin_client, applicant, permit, sent):
    add(admin_client, permit, DEPOSIT, 50)
    set_status(permit, "denied")
    sent.clear()
    after = add(admin_client, permit, COST, 80)["fee_summary"]
    assert (after["escrow_held_cents"], after["balance_due_cents"], after["not_collected_cents"]) == (0, 0, 3000)
    mail, = to(sent, applicant.user["email"])
    assert "Consultant Cost Charged" in mail["subject"]


def test_a_mistaken_cost_is_removed_from_a_closed_permit_but_a_fee_is_not(admin_client, applicant, permit, sent):
    add(admin_client, permit, DEPOSIT, 50)
    set_status(permit, "closed")
    entries = add(admin_client, permit, COST, 40)["fee_entries"]
    fee = next(e for e in entries if e["entry_type"] == FEE)
    assert agree(admin_client, "DELETE", f"{url(permit)}/fees/{fee['id']}").status_code == 409
    sent.clear()
    after = ok(agree(admin_client, "DELETE", f"{url(permit)}/fees/{entries[-1]['id']}"))["fee_summary"]
    assert (after["escrow_held_cents"], after["escrow_charged_cents"]) == (5000, 0)
    assert "removed the consultant cost of $40.00" in to(sent, applicant.user["email"])[0]["body"]


# ------------------------------------------------------------------ reports


def test_the_reports_show_costs_apart_from_fees(admin_client, permit):
    add(admin_client, permit, DEPOSIT, 100)
    add(admin_client, permit, COST, 130)
    revenue = ok(admin_client.get("/api/permits/reports/summary"))["revenue"]
    wanted = {"fees_assessed_cents": 10000, "escrow_charged_cents": 13000, "escrow_shortfall_cents": 3000, "balance_due_cents": 3000, "escrow_held_cents": 0}
    assert {name: revenue[name] for name in wanted} == wanted
    csv = admin_client.get("/api/permits/reports/summary.csv").text
    assert "Consultant Costs Charged to Escrow ($),130.00" in csv and "Consultant Costs Above Escrow ($),30.00" in csv


def test_the_ledger_report_bills_what_it_says_was_collected(admin_client, permit):
    from app.db import pool
    from app.modules.permits.fees.reconciliation import PERMIT_FEE_LINES

    add(admin_client, permit, COST, 130)
    add(admin_client, permit, PAID, 30)
    with pool.connection() as conn:
        found, = PERMIT_FEE_LINES.lines(conn, "", "", "")
    assert (found.billed_cents, found.collected_cents, found.outstanding_cents) == (23000, 13000, 10000)


def test_the_card_payment_is_for_the_fee_and_the_costs(admin_client, applicant, permit):
    from app.db import pool
    from app.modules.permits.fees.online_payments import permit_balance_cents

    other = make_permit(admin_client, applicant)
    add(admin_client, other, COST, 5)
    for kind, dollars in ((COST, 130), (DEPOSIT, 30), (FEE, 7)):
        add(admin_client, permit, kind, dollars)
    with pool.connection() as conn:
        assert permit_balance_cents(conn, permit["id"], None) == 10700
        assert permit_balance_cents(conn, other["id"], None) == 10500
