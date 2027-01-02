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
"""The number offered for the next ordinance or resolution."""
import pytest

from app.modules.agendas.document_numbers import next_number
from tests.support.agendas import make_agenda
from tests.support.integrations import staff
from tests.support.payments import ok, sql

ROUTE = "/api/agendas/next-number"


@pytest.mark.parametrize(("used", "number"), [
    ([], "2026-01"),
    (["2026-09", "2026-13", "2026-2"], "2026-14"),
    (["ORD-2026-004"], "ORD-2026-005"),
    (["ORD-2025-031", "2024-07"], "ORD-2026-001"),
    (["2027-08", "2026-03"], "2026-04"),
    (["2026-06-02", "Draft", "2026-99999"], "2026-01"),
    (["2026-99"], "2026-100"),
])
def test_the_next_number_follows_the_highest_of_the_year(used, number):
    assert next_number(used, 2026) == number


def test_each_kind_has_its_own_numbers(admin_client):
    sql("DELETE FROM agenda_ordinances")
    sql("DELETE FROM agendas")
    agenda = make_agenda(admin_client, "Resolution to publish a summary of Ordinance 2031-02", "Ordinance on trees", "Dock fees")
    for item, number in zip(agenda["items"], (" 2031-20 ", "2031-02", "2031-05"), strict=True):
        ok(admin_client.patch(f"/api/agendas/{agenda['id']}/items/{item['id']}", json={"ordinance_number": number}))

    def offered(kind, **asked):
        return ok(admin_client.get(ROUTE, params={"kind": kind, **asked}))["number"]

    assert offered("resolution", year=2031) == "2031-21"
    # "Dock fees" may be either, so its number is not given again.
    assert offered("ordinance", year=2031) == "2031-06"
    ok(admin_client.post("/api/agendas/ordinances", json={"number": "2031-08", "title": "Noise"}), 201)
    assert (offered("ordinance", year=2031), offered("resolution", year=2031)) == ("2031-09", "2031-21")


def test_without_a_year_it_is_this_year_in_the_city(admin_client, monkeypatch):
    from datetime import date

    from app.modules.agendas import document_numbers

    sql("DELETE FROM agenda_ordinances")
    sql("DELETE FROM agendas")
    monkeypatch.setattr(document_numbers, "city_today", lambda conn: date(2033, 1, 1))
    assert ok(admin_client.get(ROUTE, params={"kind": "ordinance"})) == {"number": "2033-01"}


def test_only_agenda_staff_are_offered_numbers(anon_client):
    assert anon_client.get(ROUTE, params={"kind": "ordinance"}).status_code == 401
    assert staff("agendas.view").get(ROUTE, params={"kind": "ordinance"}).status_code == 403
