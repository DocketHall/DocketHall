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
"""One reader and one writer of dollar amounts, on the server and in the browser."""

import re

import pytest

from tests.support.paths import REPO

API = REPO / "api" / "app"
WEB = REPO / "web" / "src"


def _lines(root, *suffixes):
    for path in sorted(root.rglob("*")):
        if path.suffix in suffixes and "__tests__" not in path.parts and ".test." not in path.name:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                yield path.relative_to(root).as_posix(), number, line


def _places(root, suffixes, pattern, owners):
    return [f"{name}:{number}: {line.strip()}" for name, number, line in _lines(root, *suffixes)
            if re.search(pattern, line) and name not in owners]


def test_the_server_reads_a_typed_amount_only_in_money_py():
    """Taking the commas out by hand reads "1,23" as 123 dollars."""
    pattern = r"""replace\((["'])[,$]\1, ?(["'])\2\)"""
    readings = "modules/utilities/imports.py"  # `_num_field`: meter readings, not money
    upgrade = "modules/permits/migrations.py"  # the first number in a project value that said more, as the reports counted it
    # fee_formulas.py reads numbers of hours too, and takes a comma only between thousands.
    copies = _places(API, (".py",), pattern, {"values/money.py", "values/fee_formulas.py"})
    assert [c for c in copies if not c.startswith((readings, upgrade))] == [], "Use a reader in app/values/money.py"
    assert len(copies) <= 2


def test_the_browser_reads_a_typed_amount_only_in_money_ts():
    pattern = r"replace\(/\[?[$,]+\S*, ?''\)|parseFloat\([^)]*([Aa]mt|[Aa]mount|[Ff]ee|[Pp]rice|[Ss]urcharge)"
    quantities = {"core/money.ts", "core/CustomQuestionGroups.tsx"}  # the second compares two numbers in answers
    assert _places(WEB, (".ts", ".tsx"), pattern, quantities) == [], "Use readCents() from core/money.ts"


def test_an_amount_is_typed_in_a_field_that_keeps_what_was_typed():
    """A browser empties a number field that holds "1,234.50" before the page can read it."""
    pattern = r"<input(?=[^>]*type=\"number\")[^>]*name=\"[a-z_]*(amount|price|dollars|base_fee|surcharge)[a-z_]*\""
    assert _places(WEB, (".tsx",), pattern, set()) == [], 'Use inputMode="decimal" and send the text'


@pytest.mark.parametrize("pattern", ["amount_dollars: float", "amount: float = Body"])
def test_no_request_takes_dollars_as_a_binary_number(pattern):
    assert _places(API, (".py",), re.escape(pattern), set()) == [], "Use TypedCents from app/values/bounded_types.py"


def test_a_payment_page_is_opened_only_with_an_amount_in_cents():
    """Reading the amount out of a text left it off for "$100 + $50 deposit" and took a part payment off twice."""
    assert _places(API, (".py",), r"cpteller\.com\"", {"payments/payment_links.py"}) == [], "Use build_external_payment_url()"
    assert _places(WEB, (".ts", ".tsx"), r"cpteller\.com'", {"core/paymentUrl.ts"}) == [], "Use buildPaymentUrl()"


def test_only_catalog_price_reads_what_an_application_costs():
    """An application, a renewal and a renewal bill are all priced by value_fees.catalog_price, from the rules of catalog_fees."""
    readers = [
        path.name for path in sorted((REPO / "api" / "app" / "modules" / "permits").rglob("*.py"))
        if re.search(r"""(_row|kind|item)\["(base_fee_cents|upfront_fee_cents|pricing_mode)"\]""", path.read_text(encoding="utf-8"))
    ]
    assert readers == ["applying.py", "catalog_fees.py"]  # applying.py asks for a value when the type is priced by it


def test_only_migrations_read_an_old_fee_text():
    """`parse_fee_cents` adds up a description, so "$150 + $100/hr" was shown and charged as $250."""
    readers = [path.relative_to(API).as_posix() for path in sorted(API.rglob("*.py")) if "parse_fee_cents(" in path.read_text(encoding="utf-8")]
    assert readers == ["modules/reservations/booking_fees.py", "modules/reservations/migrations.py", "values/money.py"]


def test_dollars_are_written_in_one_place():
    """The browser copies used the reader's own language, so a German one showed $1.234,50 beside $1,234.50."""
    python = re.compile(r":,\.2f|\$\{[^{}]*:\.2f")
    web = re.compile(r"currency: 'USD'|minimumFractionDigits: 2|/ 100\)\.toFixed\(2\)|\$\$\{[^}]*toFixed\(2\)")
    copies = [str(p.relative_to(API)) for p in sorted(API.rglob("*.py")) if python.search(p.read_text(encoding="utf-8"))]
    copies += [str(p.relative_to(WEB)) for p in sorted(WEB.rglob("*.ts*")) if "__tests__" not in p.parts and web.search(p.read_text(encoding="utf-8"))]
    assert copies == ["values/money.py", "core/money.ts"], "Use format_cents() or format_dollars(); in the browser formatCents() or formatMoney()"


def test_whether_a_permit_is_paid_is_said_in_one_place():
    page = (WEB / "modules" / "permits" / "workspace" / "ApplicantStatus.tsx").read_text(encoding="utf-8")
    assert "permit.payment_text" in page and "payment_status" not in page


@pytest.mark.parametrize(("rule", "pattern", "owner"), [
    ("LateFeeRule.fee_on()", r"percent_of\(.*\.percent\)|late_penalty_pct.* / ", "registry/payable.py"),
    ("surcharge_at_rate()", r"(\*|_share\(|percent_of\().*surcharge_rate", "modules/permits/reports/doli_ledger.py"),
    ("IS_OPEN", r"payment_status IN \('unpaid', ?'partial'\)", "payments/bill_status.py"),
])
def test_a_fee_rule_has_no_second_copy(rule, pattern, owner):
    """Each of these once had one, which could charge or count something else."""
    assert {place.split(":")[0] for place in _places(API, (".py",), pattern, set())} == {owner}, f"Use {rule} from {owner}"


def test_the_browser_works_out_no_price():
    """The server is asked, so that what is shown is what is charged."""
    pattern = r"(hourly_fee|daily_fee|deposit_amount|upfront_fee_cents|base_fee_cents)\)* [*+] |parseFormula|feeCents\("
    assert _places(WEB, (".ts", ".tsx"), pattern, set()) == [], "Ask the server, as useRentalPrice and usePriceForValue do"
