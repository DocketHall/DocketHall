"""A change or a look-up reaches the map, group, period or order of spots it names, and no other."""

from datetime import UTC, datetime

import pytest

from app.db import pool
from app.modules.spots import queries
from tests.support.payments import sql
from tests.support.rows import add_row, column

OPEN, START, END = (datetime(2090, month, 1, tzinfo=UTC) for month in (1, 3, 6))


def call(function, *args, **kwargs):
    with pool.connection() as conn:
        return function(conn, *args, **kwargs)


def each(function, ids, *more):
    """What the function answers for each of these."""
    return [call(function, n, *more) for n in ids]


@pytest.fixture()
def city(api_client):
    """Two maps, each with a group of one spot, a period of its own and an order for that spot."""
    made = {name: [] for name in ("maps", "groups", "spots", "periods", "orders", "bookings")}
    for n in range(2):
        place = add_row("spot_maps", name=f"Map {n}")
        group = add_row("spot_groups", map_id=place, label=f"Row {n}")
        spot = add_row("spots", map_id=place, group_id=group, label=f"S-{n}")
        period = add_row("spot_periods", name=f"Season {n}", sales_open_at=OPEN, starts_at=START, ends_at=END)
        call(queries.set_period_maps, period, [place])
        order = add_row("spot_orders", order_number=f"SPOT-{n}", period_id=period, buyer_name="Pat", buyer_email=f"pat{n}@example.com", status="held",
                        hold_expires_at=START, client_key=f"device {n}", household_key=f"home {n}", confirm_token_hash=f"hash-{n}",
                        attachment_key=f"key-{n}", total_cents=n)
        booking = add_row("spot_bookings", order_id=order, spot_id=spot, starts_at=START, ends_at=END, status="held", price_cents=n)
        for name, row in zip(made, (place, group, spot, period, order, booking), strict=True):
            made[name].append(row)
    return made


def test_each_map_is_found_with_its_own_groups_and_spots(city):
    maps = city["maps"]
    assert [row["name"] for row in each(queries.map_row, maps)] == ["Map 0", "Map 1"]
    assert each(queries.map_of_group, city["groups"]) == each(queries.map_of_spot, city["spots"]) == maps
    assert [[row["id"] for row in rows] for rows in each(queries.groups_on_map, maps)] == [[n] for n in city["groups"]]
    assert [[row["id"] for row in rows] for rows in each(queries.spots_on_map, maps)] == [[n] for n in city["spots"]]
    assert call(queries.count_maps, maps[:1]) == 1
    empty = add_row("spot_maps", name="Empty")
    assert [call(queries.has_bookings, map_id=n) for n in (*maps, empty)] == [True, True, False]


def test_each_period_has_its_own_maps_and_orders(city):
    periods, maps = city["periods"], city["maps"]
    add_row("spot_periods", name="Without orders or maps", sales_open_at=OPEN, starts_at=START, ends_at=END)
    empty = column("spot_periods", "id")[-1]
    assert [row["name"] for row in each(queries.period_row, periods)] == ["Season 0", "Season 1"]
    assert each(queries.maps_of_period, [*periods, empty]) == [maps[:1], maps[1:], []]
    assert each(queries.shows_a_map, [*periods, empty]) == [True, True, False]
    assert [call(queries.period_covers_map, periods[0], place) for place in maps] == [True, False]
    assert not call(queries.period_covers_map, empty, maps[0])
    assert each(queries.period_has_orders, [*periods, empty]) == each(queries.period_has_live_orders, [*periods, empty]) == [True, True, False]
    assert [[row["id"] for row in call(queries.search_orders, n, "", 10, 0)] for n in periods] == [[n] for n in city["orders"]]
    add_row("spot_orders", order_number="SPOT-2", period_id=periods[0], buyer_name="Kim", status="held")
    assert [row["order_number"] for row in call(queries.search_orders, periods[0], "s-0", 10, 0)] == ["SPOT-0"]


def test_a_spot_is_sold_only_in_a_period_that_covers_it(city):
    assert [[row["id"] for row in call(queries.spots_for_sale, period, 0, city["spots"])] for period in city["periods"]] == [[n] for n in city["spots"]]
    assert call(queries.spots_for_sale, city["periods"][0], 0, city["spots"][1:]) == []
    assert [call(queries.taken_spots, n, START, END) for n in city["maps"]] == [{n} for n in city["spots"]]


def test_each_order_is_found_by_its_own_number_link_and_device(city):
    orders = city["orders"]
    assert [row["order_number"] for row in each(queries.order_row, orders)] == ["SPOT-0", "SPOT-1"]
    assert [call(queries.order_by_number, f"SPOT-{n}")["id"] for n in range(2)] == orders
    assert [call(queries.order_by_token, f"hash-{n}")["id"] for n in range(2)] == orders
    assert [[row["id"] for row in rows] for rows in each(queries.bookings_of_order, orders)] == [[n] for n in city["bookings"]]
    assert [row["total_cents"] for row in each(queries.order_totals, orders)] == [0, 1]
    assert [row["order_id"] for row in each(queries.booking_with_payment, city["bookings"])] == orders
    add_row("spot_bookings", order_id=orders[1], spot_id=city["spots"][0], starts_at=END, ends_at=datetime(2090, 7, 1, tzinfo=UTC), status="cancelled")
    assert call(queries.count_client_spots, "device 1") == 1
    assert [call(queries.count_household_spots, n, "home 1") for n in city["periods"]] == [0, 1]
    assert call(queries.count_household_spots, city["periods"][1], "home 0") == 0
    assert [(row["id"], row["spots"]) for row in call(queries.orders_of_buyer, "pat1@example.com", 10)] == [(orders[1], "Map 1 #S-1")]


def test_an_expired_order_is_held_to_the_limit_of_its_own_household(city):
    first, second = city["orders"]
    for order, limit in zip(city["orders"], (0, 1), strict=True):
        call(queries.update_period, call(queries.order_row, order)["period_id"], {"household_limit": limit}, shown=dict)
    add_row("spot_bookings", order_id=second, spot_id=city["spots"][1], starts_at=START, ends_at=END, status="expired")
    assert each(queries.is_over_household_limit, [first, second]) == [False, True]


def test_a_change_to_one_order_leaves_the_others(city):
    _, order = city["orders"]
    sql("UPDATE spot_orders SET hold_expires_at = '2020-01-01'")
    call(queries.wait_for_link, order, "new", 5)
    assert column("spot_orders", "confirm_token_hash") == ["hash-0", "new"]
    assert [until.year == 2020 for until in column("spot_orders", "hold_expires_at")] == [True, False]
    call(queries.save_answers, city["bookings"][1], {"boat": "Skiff"})
    assert column("spot_bookings", "answers") == [{}, {"boat": "Skiff"}]
    call(queries.cancel_booking, city["bookings"][1], 50)
    assert (column("spot_bookings", "status"), column("spot_bookings", "refunded_cents")) == (["held", "cancelled"], [0, 50])
    call(queries.set_order_state, order, status="confirmed", payment_status="paid")
    assert column("spot_orders", "status") == ["held", "confirmed"]


def test_cancelling_one_order_cancels_its_own_bookings(city):
    call(queries.cancel_orders, city["orders"][1:])
    assert column("spot_orders", "status") == column("spot_bookings", "status") == ["held", "cancelled"]


def test_only_orders_of_that_period_wait_for_payment(city):
    for n in range(2):
        call(queries.set_order_state, city["orders"][n], status="awaiting_payment", payment_status="unpaid")
    assert [[row["id"] for row in rows] for rows in each(queries.lock_orders_awaiting_payment, city["periods"])] == [[n] for n in city["orders"]]


def test_only_abandoned_orders_of_that_period_are_deleted(city):
    assert call(queries.delete_abandoned_orders, city["periods"][1]) == []
    for order in city["orders"]:
        call(queries.set_order_state, order, status="cancelled", payment_status="unpaid")
    assert call(queries.delete_abandoned_orders, city["periods"][1]) == ["key-1"]
    assert column("spot_orders", "id") == city["orders"][:1]


def test_deleting_a_group_or_a_map_or_a_period_leaves_the_others(city):
    for order in city["orders"]:
        call(queries.set_order_state, order, status="cancelled", payment_status="unpaid")
    call(queries.delete_abandoned_bookings, map_id=city["maps"][1])
    assert column("spot_bookings", "id") == city["bookings"][:1]
    call(queries.delete_abandoned_orders, city["periods"][1])
    call(queries.delete_group, city["groups"][1])
    assert (column("spot_groups", "id"), column("spots", "id")) == (city["groups"][:1], city["spots"][:1])
    call(queries.delete_period, city["periods"][1])
    call(queries.delete_map, city["maps"][1])
    assert (column("spot_periods", "id"), column("spot_maps", "id")) == (city["periods"][:1], city["maps"][:1])


def test_changing_the_maps_of_one_period_keeps_those_of_the_others(city):
    call(queries.set_period_maps, city["periods"][1], city["maps"])
    assert each(queries.maps_of_period, city["periods"]) == [city["maps"][:1], city["maps"]]


def test_what_was_paid_for_is_not_deleted_with_what_was_abandoned(city):
    abandoned, paid = city["orders"]
    call(queries.set_order_state, abandoned, status="cancelled", payment_status="unpaid")
    call(queries.set_order_state, paid, status="cancelled", payment_status="paid")
    call(queries.delete_abandoned_bookings, map_id=city["maps"][1])
    assert column("spot_bookings", "id") == city["bookings"]
    assert call(queries.delete_abandoned_orders, city["periods"][1]) == []
    assert not call(queries.period_has_live_orders, city["periods"][1])
    assert call(queries.forget_attachments) == ["key-0"]
    assert call(queries.forget_attachments) == []
    assert column("spot_orders", "attachment_key") == ["", "key-1"]


def test_maps_and_periods_that_are_not_in_use_are_not_shown(city):
    for table in ("spot_maps", "spot_periods"):
        sql(f"UPDATE {table} SET is_active = FALSE WHERE name LIKE '%% 0'")
    add_row("spot_periods", name="Over", sales_open_at="2020-01-01", starts_at="2020-02-01", ends_at="2020-03-01")
    assert [row["name"] for row in call(queries.active_maps)] == ["Map 1"]
    assert [row["name"] for row in call(queries.public_periods, 10, 0)] == ["Season 1"]


def test_an_emailed_link_opens_an_order_only_while_it_is_held(city):
    sql("UPDATE spot_orders SET confirm_token_hash = '' WHERE id = %s", city["orders"][0])
    assert call(queries.order_by_token, "") is None
    call(queries.set_order_state, city["orders"][1], status="cancelled", payment_status="unpaid")
    assert call(queries.order_by_token, "hash-1") is None


def test_only_the_map_that_is_changed_is_locked(city):
    with pool.connection() as conn, conn.transaction():
        queries.lock_map(conn, city["maps"][1])
        assert [sql("SELECT 1 FROM spot_maps WHERE id = %s FOR UPDATE SKIP LOCKED", n) is not None for n in city["maps"]] == [True, False]
