"""What hours of a facility cost, and how its times are written."""
import json

import pytest

from app.civic_time import clock_in_words
from app.money import parse_fee_cents
from app.modules.reservations.reservation_rules import compute_reservation_fee
from tests.support.paths import REPO


@pytest.mark.parametrize("case", json.loads((REPO / "tests/fixtures/rental_prices.json").read_text(encoding="utf-8")))
def test_the_price_is_the_one_the_form_shows(case):
    """web/src/modules/calendar/__tests__/rentalPrice.test.js reads the same file."""
    start, end = (int(t[:2]) * 60 + int(t[3:]) if t else 0 for t in (case["from"], case["to"]))
    assert parse_fee_cents(compute_reservation_fee(case["mode"], start, end, *case["hall"])) == case["cents"]


def test_some_hours_never_cost_more_than_the_day():
    def fee(hours):
        return compute_reservation_fee("hourly", 9 * 60, (9 + hours) * 60, "$75.00", "$25.00", "$100.00")

    assert fee(2) == "$50.00 + $100.00 deposit"
    assert fee(4) == "$75.00 + $100.00 deposit"


def test_times_are_written_as_people_read_them():
    assert [clock_in_words(t) for t in ("00:00", "12:30", "18:00", "soon")] == ["12:00 AM", "12:30 PM", "6:00 PM", "soon"]
