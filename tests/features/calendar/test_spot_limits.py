"""Many buyers may share one internet address in the minute that Pick-a-Spot sales open."""

import pytest

from app.limits import rate_limit

ORDERS = "/api/calendar/spots/public/orders"


@pytest.fixture()
def limited(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    yield
    rate_limit.rate_limiter.reset()


def test_neighbours_can_finish_what_they_hold(anon_client, limited):
    # No such order: the limit comes before the answer.
    steps = [anon_client.post(f"{ORDERS}/none-{n}/{step}", data={"payload": "{}"}).status_code
             for n in range(40) for step in ("details", "pay-later", "extend")]
    assert 429 not in steps
    assert anon_client.post(ORDERS, json={}).status_code == 422


def test_new_reservations_from_one_address_are_still_limited(anon_client, limited):
    answers = [anon_client.post(ORDERS, json={}).status_code for _ in range(61)]
    assert answers == [422] * 60 + [429]
