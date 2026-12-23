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

"""The web app only calls addresses the API has. Frontend tests stand in for the API, so only this sees a typo."""

from __future__ import annotations

from app.main import app

from tests.support.paths import REPO
from tests.support.web_addresses import addresses_in, is_served, web_addresses


def test_every_api_address_the_web_app_calls_exists():
    routes = list(app.openapi()["paths"])
    calls = web_addresses(REPO / "web" / "src")
    assert len(calls) > 300, "the scan stopped finding the web app's calls"
    missing = {address: files for address, files in calls.items() if not is_served(address, routes)}
    assert not missing, f"The API has no route for these: {missing}"


def test_addresses_are_read_from_constants_templates_and_queries():
    source = (
        "const BASE = '/api/spots';\n"
        "api(`${BASE}/orders/${o.id}?x=1`);\n"
        "api(`/api/bills${proof({ a: 1 })}`);\n"
    )
    assert addresses_in(source) == ["/api/spots/orders/{}", "/api/bills{}"]


def test_a_misspelled_address_is_not_served():
    routes = ["/api/bills/{bill_id}/receipt.pdf"]
    assert is_served("/api/bills/{}/receipt.pdf{}", routes)
    assert not is_served("/api/bills/{}/reciept.pdf", routes)
    assert not is_served("/api/bills/{}", routes)
