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
"""Source rules for billing that no request could show."""

import re

from tests.support.paths import REPO


def test_spreadsheets_are_written_only_with_the_writer_that_disarms_formulas():
    app = REPO / "api" / "app"
    raw = [str(p.relative_to(app)) for p in app.rglob("*.py") if "csv.writer(" in p.read_text(encoding="utf-8")]
    assert raw == ["answers/csv_utils.py"]


def _app_files(folder: str = ""):
    root = REPO / "api" / "app"
    return ((str(p.relative_to(root)), p.read_text(encoding="utf-8")) for p in (root / folder).rglob("*.py"))


def test_what_a_permit_owes_is_worked_out_in_one_place():
    copies = [name for name, text in _app_files() if "asked_for(" in text and name.startswith("modules/permits/")]
    assert copies == ["modules/permits/fees/totals.py"], "Use permit_fee_totals()"


def test_the_reconciliation_report_only_adds_up():
    """What counts as billed or outstanding is decided by whoever keeps the record, bill by bill and permit by permit."""
    text = dict(_app_files("payments"))["payments/reconciliation.py"]
    assert "rolled_over" not in text and "max(0" not in text


def test_what_a_bill_owes_is_worked_out_in_one_place():
    copies = [
        f"{name}:{number}" for name, text in _app_files() for number, line in enumerate(text.splitlines(), 1)
        if re.search(r"amount_due_cents.* - .*amount_paid_cents", line) and name != "payments/bill_status.py" and "SUM(" not in line
    ]
    assert copies == [], "Use owed_cents() or unpaid_cents() from payments/bill_status.py"


def test_queries_name_the_same_open_and_settled_bills_as_the_code():
    """SQL has to spell the statuses out, so this compares them with the constants."""
    from app.payments.bill_status import OPEN_BILL_STATUSES, SETTLED_BILL_STATUSES

    known = {frozenset(OPEN_BILL_STATUSES), frozenset(SETTLED_BILL_STATUSES)}
    given_back = frozenset({"waived", "refunded"})  # a period billed for nothing may be billed again
    for name, text in _app_files():
        if name.startswith(("payments/", "modules/utilities/", "modules/citations/")) and not name.endswith("schema.py"):
            for found in re.findall(r"payment_status (?:NOT )?IN \(([^)]*)\)", text):
                statuses = frozenset(re.findall(r"'(\w+)'", found))
                assert statuses in known or (statuses == given_back and name.endswith("billed_periods.py")), f"{name}: {found}"
        assert name in ("payments/bill_status.py", "payments/values.py") or not re.search(r'"(unpaid|partial)", "(partial|unpaid)"', text), name


def test_the_browser_does_not_work_out_what_a_bill_owes():
    web = REPO / "web" / "src"
    copies = [str(p.relative_to(web)) for p in web.rglob("*.ts*") if "__tests__" not in p.parts
              and re.search(r"amount_due\)? *- .*amount_paid", p.read_text(encoding="utf-8"))]
    assert copies == [], "Use remainingCents() from core/billPayments.ts"


def test_whoever_records_money_on_a_bill_tells_what_waits_for_it():
    """A renewal whose bill was paid stayed where it was, because only payments on the permit itself were followed."""
    for name, text in _app_files("payments"):
        records = len(re.findall(r"'payment', %s|add_transaction\([^)]*\"payment\"|\"payment\" if change_cents", text))
        assert records == 0 or "go_on_if_paid(" in text, name
        if name != "payments/paid_bills.py":  # the permit is locked before the bill
            assert text.count(" go_on_if_paid(") == text.count(" lock_before_payment("), name
    callers = {name for name, text in _app_files() if "go_on_if_paid(" in text}
    assert callers == {"payments/paid_bills.py", "payments/bills.py", "payments/bill_checkout.py", "payments/bill_imports.py"}


def test_a_statement_that_is_undone_gives_back_what_it_carried():
    """Deleting or waiving one also forgave the older debt that it asked for."""
    text = dict(_app_files("payments"))
    assert "give_back(conn, existing, deleted=True)" in text["payments/bills.py"].split("def delete_bill(")[1]
    deleting = {name for name, source in text.items() if "DELETE FROM municipal_bills" in source}
    assert deleting == {"payments/bill_queries.py"}, "Call delete_bill() in bill_queries.py"
    for name, source in text.items():
        if re.search(r"bill_queries\.delete_bill\(|next_status = \"refunded\"|wanted in \(\"paid\", \"waived\"\)", source):
            assert "give_back(" in source, name
