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
"""A board's meetings have an address of their own, which another website can link to."""
from tests.support.agendas import make_agenda, patch_agenda
from tests.support.payments import ok, sql


def addresses(client):
    return {b["slug"]: b["name"] for b in ok(client.get("/api/agendas/boards/public"))}


def test_every_board_has_an_address_and_a_renamed_one_keeps_the_old(admin_client, anon_client):
    from app.modules.agendas.helpers import load_preferences
    from app.db import pool

    with pool.connection() as conn:
        boards = load_preferences(conn)["bodies"]
    assert set(addresses(anon_client).values()) >= set(boards)
    assert addresses(anon_client)["city-council"] == "City Council"

    meeting = make_agenda(admin_client, "Docks")
    sql("UPDATE agendas SET body = 'Harbor & Docks Panel' WHERE id = %s", meeting["id"])
    assert "harbor-docks-panel" not in addresses(anon_client), "a draft says nothing"
    patch_agenda(admin_client, meeting["id"], status="finalized")
    assert addresses(anon_client)["harbor-docks-panel"] == "Harbor & Docks Panel"
    sql("UPDATE agendas SET body = '2026' WHERE id = %s", meeting["id"])
    assert "2026" not in addresses(anon_client), "a number is the address of a meeting"


def test_a_link_to_a_board_has_a_preview(anon_client):
    def title(path):
        return anon_client.get("/api/public/share-card", params={"path": path}).text

    assert "City Council meetings" in title("/agendas/city-council")
    assert " meetings — " not in title("/agendas/no-such-board")
