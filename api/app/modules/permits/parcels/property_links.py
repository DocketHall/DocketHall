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

"""Which parcel a permit is for: ``permits.property_id``.

The parcel number and address on a permit are what the applicant typed, and stay so. The link is found from them once, so
that it holds when staff correct the address of the parcel.
"""
from ....db.rows import Conn

_BY_NUMBER = """
UPDATE permits p SET property_id = pp.id FROM permit_parcels pp
WHERE p.property_id IS NULL AND BTRIM(p.parcel_id) <> '' AND LOWER(BTRIM(p.parcel_id)) = LOWER(BTRIM(pp.parcel_id))
"""
# The address counts only for a permit without a parcel number, and only where one parcel has it.
_BY_ADDRESS = """
UPDATE permits p SET property_id = pp.id FROM (
    SELECT LOWER(BTRIM(address)) AS address, MIN(id) AS id FROM permit_parcels
    WHERE BTRIM(address) <> '' GROUP BY LOWER(BTRIM(address)) HAVING COUNT(*) = 1
) pp
WHERE p.property_id IS NULL AND BTRIM(p.parcel_id) = '' AND LOWER(BTRIM(p.property_address)) = pp.address
"""


def link_permits_to_parcels(conn: Conn, permit_id: int | None = None) -> None:
    """Link the permits that have no parcel yet, or only this one. Call it when a permit or a parcel is added or changed."""
    for link in (_BY_NUMBER, _BY_ADDRESS):
        if permit_id is None:
            conn.execute(link)
        else:
            conn.execute(link + "AND p.id = %s", (permit_id,))


def link_moved_permit(conn: Conn, permit_id: int) -> None:
    """Find the parcel again, after the parcel number or address on the permit changed."""
    conn.execute("UPDATE permits SET property_id = NULL WHERE id = %s", (permit_id,))
    link_permits_to_parcels(conn, permit_id)


def find_or_create_parcel_for_permit(conn: Conn, permit: dict, *, allow_create: bool = False) -> int | None:
    linked = conn.execute("SELECT property_id FROM permits WHERE id = %s AND property_id IS NOT NULL", (permit.get("id"),)).fetchone()
    if linked:
        return linked["property_id"]
    pid_str = (permit.get("parcel_id") or "").strip()
    addr_str = (permit.get("property_address") or "").strip()
    if not pid_str and not addr_str:
        return None
    if pid_str:
        row = conn.execute(
            "SELECT id FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)",
            (pid_str,),
        ).fetchone()
        if row:
            return row["id"]
    if addr_str:
        row = conn.execute(
            "SELECT id FROM permit_parcels WHERE LOWER(address) = LOWER(%s) ORDER BY id ASC LIMIT 1",
            (addr_str,),
        ).fetchone()
        if row:
            return row["id"]
    if not allow_create:
        return None
    gen_pid = pid_str or f"ADDR-{permit['id']}"
    row = conn.execute(
        # The owner stays empty: the applicant typed that name, and a property record must not repeat it as a fact.
        "INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING id",
        (gen_pid, addr_str),
    ).fetchone()
    if row:
        link_permits_to_parcels(conn)
        return row["id"]
    existing = conn.execute(
        "SELECT id FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)",
        (gen_pid,),
    ).fetchone()
    return existing["id"] if existing else None
