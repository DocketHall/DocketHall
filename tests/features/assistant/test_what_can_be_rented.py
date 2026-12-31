"""The public assistant is told what the city rents: deposits, and the spots on sale with their prices and dates."""
import json

from tests.features.calendar.test_spot_reservations import _hold, _setup
from tests.support.assistant import PUBLIC, done, sql


def rentals():
    return done("list_spot_rentals", PUBLIC)["rentals"]


def test_residents_are_told_the_seasons_prices_and_dates(admin_client, anon_client):
    # Paying later, so that a spot can be held without card payments.
    map_id, period_id, spots = _setup(admin_client, pay_later_days=7)
    assert _hold(anon_client, period_id, [spots["1"]], "buyer@example.com").status_code == 201
    [season] = rentals()
    [(name, link_name)] = sql("SELECT name, link_name FROM spot_periods")
    [(map_name,)] = sql("SELECT name FROM spot_maps")
    assert season == {
        "name": name,
        "what": [{"name": map_name, "description": ""}],
        "price_per_spot": "$40.00",
        "sales_open_at": "2020-03-01T08:00",
        "sales_close_at": "",
        "use_starts_at": "2031-04-01T00:00",
        "use_ends_at": "2031-10-31T23:59",
        "on_sale_now": True,
        "residents_only": False,
        "url": f"/reserve/{link_name}",
    }
    assert "buyer@example.com" not in json.dumps(season) and "Pat Doe" not in json.dumps(season)


def test_a_group_with_its_own_price_gives_a_range(admin_client):
    map_id, _, _ = _setup(admin_client)
    sql(
        "INSERT INTO spot_groups (map_id, label, pos_row, pos_col, price_cents) VALUES (%s, 'South', 5, 0, 6550)", map_id
    )
    assert rentals()[0]["price_per_spot"] == "$40.00 to $65.50"


def test_a_season_that_is_off_or_has_no_open_diagram_is_left_out(admin_client):
    map_id, period_id, _ = _setup(admin_client)
    sql("UPDATE spot_maps SET is_active = FALSE WHERE id = %s", map_id)
    assert rentals() == []
    sql("UPDATE spot_maps SET is_active = TRUE WHERE id = %s", map_id)
    sql("UPDATE spot_periods SET is_active = FALSE WHERE id = %s", period_id)
    assert rentals() == []


def test_a_facility_is_listed_with_its_deposit_and_rules(admin_client):
    sql(
        "INSERT INTO reservable_facilities (name, daily_fee_cents, deposit_amount_cents, rules) "
        "VALUES ('Hall', 8000, 10000, 'No glitter')"
    )
    [hall] = done("list_facilities", PUBLIC)["facilities"]
    assert (hall["daily_fee"], hall["deposit_amount"], hall["rules"]) == ("$80.00", "$100.00", "No glitter")


def test_a_diagram_with_no_spots_yet_shows_the_season_price(admin_client):
    _setup(admin_client)
    sql("DELETE FROM spots")
    sql("DELETE FROM spot_groups")
    assert rentals()[0]["price_per_spot"] == "$40.00"
