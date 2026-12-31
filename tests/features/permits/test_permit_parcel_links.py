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


"""A permit points to its parcel, found once from the number or address that the applicant typed."""
import pytest
from app.db import pool
from app.modules.permits.migrations import MIGRATIONS

from tests.support.payments import make_permit, ok, sql
from tests.support.questions import agree

PARCELS = "/api/permits/parcels"
CHANGE = next(change for change in MIGRATIONS if change.name == "parcel_and_paid_fee_references")


def add_parcel(admin, number, address="") -> int:
    return ok(admin.post(PARCELS, json={"parcel_id": number, "address": address}), 201)["id"]


def linked(permit) -> int | None:
    return sql("SELECT property_id FROM permits WHERE id = %s", permit["id"])[0]


@pytest.fixture()
def permit(admin_client, applicant_client):
    """Permits with a parcel number and an address of their own."""
    def make(number="", address="1 Elm St"):
        return make_permit(admin_client, applicant_client, parcel_id=number, property_address=address)

    return make


def test_the_number_is_used_before_the_address(admin_client, permit):
    first, second = add_parcel(admin_client, "A-1", "1 Elm St"), add_parcel(admin_client, "A-2", "2 Elm St")
    assert linked(permit(" a-2 ", "1 Elm St")) == second
    assert linked(permit("", "1 ELM ST ")) == first
    assert linked(permit("A-9", "1 Elm St")) is None  # a number that no parcel has is not read as another parcel


def test_an_address_of_two_parcels_names_neither(admin_client, permit):
    for number in ("A-1", "A-2"):
        add_parcel(admin_client, number, "1 Elm St")
    add_parcel(admin_client, "A-3")
    assert linked(permit("", "1 Elm St")) is None


def test_a_parcel_added_later_finds_its_permits(admin_client, permit):
    mine, other = permit("B-1"), permit("B-2")
    parcel = add_parcel(admin_client, "b-1")
    assert (linked(mine), linked(other)) == (parcel, None)


def test_the_link_stays_when_staff_correct_the_parcel_and_moves_when_they_correct_the_permit(admin_client, permit):
    first, second = add_parcel(admin_client, "C-1", "1 Elm St"), add_parcel(admin_client, "C-2", "2 Elm St")
    made = permit("", "1 Elm St")
    ok(admin_client.patch(f"{PARCELS}/{first}", json={"address": "1 Elm Street North"}))
    ok(agree(admin_client, "PATCH", f"/api/permits/{made['id']}", json={"review_notes": "Checked"}))
    assert linked(made) == first
    profile = ok(admin_client.get(f"{PARCELS}/profile", params={"parcel_id": "C-1"}))
    assert [found["id"] for found in profile["permits"]] == [made["id"]]
    counts = {place["id"]: place["active_permits"] for place in ok(admin_client.get(f"{PARCELS}/map"))}
    assert (counts[first], counts[second]) == (1, 0)
    ok(agree(admin_client, "PATCH", f"/api/permits/{made['id']}", json={"parcel_id": "C-2"}))
    assert linked(made) == second


def test_a_permit_outlives_its_parcel(admin_client, permit):
    parcel = add_parcel(admin_client, "D-1")
    made = permit("D-1")
    ok(agree(admin_client, "DELETE", f"{PARCELS}/{parcel}"))
    assert sql("SELECT property_id, parcel_id FROM permits WHERE id = %s", made["id"]) == (None, "D-1")


def test_an_upgrade_links_permits_and_drops_payments_of_fees_that_are_gone(admin_client, permit):
    parcel, made = add_parcel(admin_client, "E-1"), permit("E-1")
    with pool.connection() as conn:
        conn.execute("ALTER TABLE permits DROP COLUMN property_id")
        conn.execute("ALTER TABLE permit_fee_entries DROP CONSTRAINT permit_fee_entries_paid_fee_id_fkey")
        conn.execute("DROP INDEX permit_fee_entries_paid_fee_idx")
        add = "INSERT INTO permit_fee_entries (permit_id, entry_type, description, paid_fee_id) VALUES (%s, %s, 'x', %s) RETURNING id"
        fee = conn.execute(add, (made["id"], "fee", None)).fetchone()[0]
        kept, lost = (conn.execute(add, (made["id"], "payment", of)).fetchone()[0] for of in (fee, 999999999))
        for _ in range(2):  # a restore does it once more
            CHANGE.apply(conn)
        assert conn.execute("SELECT property_id FROM permits WHERE id = %s", (made["id"],)).fetchone()[0] == parcel
        paid = dict(conn.execute("SELECT id, paid_fee_id FROM permit_fee_entries WHERE id = ANY(%s)", ([kept, lost],)).fetchall())
        assert paid == {kept: fee, lost: None}
        conn.rollback()
