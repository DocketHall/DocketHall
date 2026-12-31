"""Fees that a city writes as a formula: what is read, what is refused, and what they come to."""
from fractions import Fraction

import pytest

from app.values.fee_formulas import FORMULA_LENGTH, FormulaError, Measure, read_formula, require_formula
from app.values.money import MAX_ENTERED_CENTS, cents_or_zero, format_cents

HOURS = Measure("hours", "hour", ("hr", "hrs"), samples=(Fraction(1, 2), 1, 24))
VALUE = Measure("value", "value", is_money=True, samples=(1, 1_000_000))


def cents(text, **values):
    return read_formula(text, (HOURS, VALUE)).cents(**values)


@pytest.mark.parametrize("typed,shown", [
    ("150 + 100 per hour", "$150.00 + $100.00 per hour"),
    ("$25/hr", "$25.00 per hour"),
    ("$1,500", "$1,500.00"),
    (".5", "$0.50"),
    ("Free", "$0.00"),
    ("hours * 20", "hours × $20.00"),
    ("20 * hours", "$20.00 × hours"),
    ("50 + 1.5% of value", "$50.00 + 1.5% of value"),
    ("5 per 1,000 of value", "$5.00 per $1,000.00 of value"),
    ("10 per 2 hours", "$10.00 per 2 of hours"),
    ("$0.005 per value", "$0.005 per value"),
    ("(50 + 20) per hour", "($50.00 + $20.00) per hour"),
    ("50 + (20 - 5)", "$50.00 + ($20.00 - $5.00)"),
    ("100 - (20 - 5)", "$100.00 - ($20.00 - $5.00)"),
    ("60 / (2 * 3)", "$60.00 / (2 × 3)"),
    ("MIN($1,000.00, 20 per hour)", "min($1,000.00, $20.00 per hour)"),
    ("5 * round_up(value / 1000)", "$5.00 × round_up(value / $1,000.00)"),
    ("20 per hour × 2", "$20.00 per hour × 2"),
    ("2 × $5", "2 × $5.00"),
])
def test_a_formula_is_kept_as_people_read_it(typed, shown):
    formula = read_formula(typed, (HOURS, VALUE))
    assert formula.text == shown
    again = read_formula(shown, (HOURS, VALUE))
    assert again.text == shown
    assert again.cents(hours=3, value=2500) == formula.cents(hours=3, value=2500)


@pytest.mark.parametrize("text,values,expected", [
    ("$150 + 100 per hour", {"hours": 3}, 45000),
    ("$150 + 100 per hour", {"hours": Fraction(5, 2)}, 40000),
    ("(150 + 100) per hour", {"hours": 3}, 75000),
    ("$10 per hour", {"hours": Fraction(5, 6)}, 833),
    ("$10.01 per hour", {"hours": Fraction(1, 2)}, 501),  # half a cent goes up
    ("$50 + 1.5% of value", {"value": 10_000}, 20000),
    ("$5 per 1000 of value", {"value": 2500}, 1250),
    ("$5 × round_up(value / 1000)", {"value": 2500}, 1500),
    ("$5 × round_up(value / 1000)", {"value": 2000}, 1000),
    ("max($40, 15 per hour)", {"hours": 2}, 4000),
    ("max($40, 15 per hour)", {"hours": 4}, 6000),
    ("min($40, 15 per hour)", {"hours": 4}, 4000),
    ("100 - 20 - 5", {}, 7500),
    ("60 / 2 / 3", {}, 1000),
    ("10 + 5 * 2", {}, 2000),
    ("max($0, 20 × (hours - 2))", {"hours": 1}, 0),
    ("max($0, 20 × (hours - 2))", {"hours": 5}, 6000),
    ("10% of 50", {}, 500),
    ("(10% + 5%) of 50", {}, 750),
    ("(value / $1,000) × 5", {"value": 2500}, 1250),
    ("$5 per hour + 1% of value", {"hours": 2, "value": 1000}, 2000),
])
def test_what_a_formula_comes_to(text, values, expected):
    assert cents(text, **values) == expected


@pytest.mark.parametrize("typed,says", [
    ("Call us", "“call” means nothing here"),
    ("", "stops too early"),
    ("$50 +", "stops too early"),
    ("+ $50", "missing before “+”"),
    ("-5", "missing before “-”"),
    ("$50 $20", "missing before “$20”"),
    ("$50 hours", "missing before “hours”"),
    ("$50 deposit", "“deposit” means nothing here"),
    ("$50; drop", "“; drop” cannot be read"),
    ("__import__(1)", "“__import__” means nothing here"),
    ("2 ** 9", "missing before “×”"),
    ("($50", "closing bracket"),
    ("$50)", "missing before “)”"),
    ("min $50", "with brackets"),
    ("$5 per min", "with brackets"),
    ("min($50)", "two or more"),
    ("min(100,200)", "without the comma"),
    ("max(5 per hour,$100,200)", "without the comma"),
    ("round_up(1.5, 2)", "takes one number"),
    ("$5%", "not both"),
    ("$1.23.4", "cannot be read"),
    ("1,23", "missing before"),
    ("hours", "Multiply it by one, such as $10 × hours"),
    ("$50 + hours", "“hours” is not an amount"),
    ("$5 × $3", "Two amounts cannot be multiplied"),
    ("5% + $3", "“5%” is not an amount"),
    ("$5 × round_up($3)", "Two amounts cannot be multiplied"),
    ("$60 / $2", "where a number is needed"),
    ("$60 / (hours + 1)", "not by “hours + 1”"),
    ("hours × hours", "Multiply it by one"),
    ("$60 / 0", "divided by zero"),
    ("$60 / (2 - 2)", "divided by zero"),
    ("$50 + $60 / 0", "divided by zero"),
    ("$5 per 0 hours", "After “per”"),
    ("$5 per 10% of value", "After “per”"),
    ("$5 per $2 hours", "without the $"),
    ("$20 - $30", "less than nothing."),
    ("$20 × (hours - 1)", "when hours is 0.5"),
    ("$99999999", "the most that can be charged"),
    ("$99999 × value", "Two amounts cannot be multiplied"),
    ("999999% of value", "the most that can be charged"),
    ("1" * (FORMULA_LENGTH + 1), "at most 200 characters"),
])
def test_what_cannot_be_read_is_refused_with_the_reason(typed, says):
    with pytest.raises(FormulaError) as refused:
        read_formula(typed, (HOURS, VALUE))
    assert says in str(refused.value)


def test_a_fee_without_measures_says_what_it_can_be():
    assert read_formula("$50 + $25").cents() == 7500
    with pytest.raises(FormulaError, match=r"such as \$75 or \$50 \+ \$25"):
        read_formula("$50 per hour")


def test_one_amount_becomes_a_rate():
    plain = read_formula("25", (HOURS,))
    assert plain.is_one_amount and not plain.uses(HOURS)
    rate = plain.each(HOURS)
    assert (rate.text, rate.uses(HOURS), rate.is_one_amount, rate.cents(hours=2)) == ("$25.00 per hour", True, False, 5000)


def test_a_formula_that_falls_below_zero_neither_pays_people_nor_is_free():
    formula = read_formula("$20 × (hours - 1)", (Measure("hours", "hour", samples=(1,)),))
    assert formula.cents(hours=1) == 0
    with pytest.raises(FormulaError, match="less than nothing"):
        formula.cents(hours=0)


def test_a_route_names_the_field():
    with pytest.raises(Exception) as refused:
        require_formula("Call us", "daily_fee")
    assert refused.value.detail[0]["loc"] == ["body", "daily_fee"]
    assert require_formula("75", "daily_fee").cents() == 7500


def test_the_largest_charge_and_the_longest_formula_are_accepted():
    assert read_formula(format_cents(MAX_ENTERED_CENTS)).cents() == MAX_ENTERED_CENTS
    longest = "1" + "+1" * (FORMULA_LENGTH // 2 - 1) + " "
    assert read_formula(longest.replace("+1", " +1", 1).strip()).cents() == FORMULA_LENGTH // 2 * 100


def test_an_amount_may_be_nothing_or_the_most_that_can_be_charged():
    assert [cents_or_zero(typed) for typed in (0, "$0", MAX_ENTERED_CENTS)] == [0, 0, MAX_ENTERED_CENTS]
    for wrong in (-1, MAX_ENTERED_CENTS + 1):
        with pytest.raises(ValueError, match="Enter an amount from"):
            cents_or_zero(wrong)
