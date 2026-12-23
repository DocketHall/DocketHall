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

"""A module is added by adding its folder. The one here is in tests/fixtures/modules/garden_plots."""

import pytest

from tests.support.integrations import staff
from tests.support.modules import garden_plots_installed
from tests.support.payments import ok

SWITCH = "/api/modules/admin/garden_plots"


@pytest.fixture()
def garden_plots(api_app, monkeypatch):
    with garden_plots_installed(api_app, monkeypatch) as module:
        yield module


def _menus(client):
    return [group["label"] for module in ok(client.get("/api/modules"))["modules"] for group in module["nav_groups"]]


def test_nothing_of_it_is_there_before(admin_client):
    assert admin_client.get("/api/garden-plots").status_code == 404
    assert "Garden Plots" not in _menus(admin_client)


@pytest.mark.usefixtures("garden_plots")
def test_its_pages_menu_and_permission_appear(admin_client):
    assert ok(admin_client.get("/api/garden-plots")) == []
    assert _menus(admin_client)[-1] == "Garden Plots"
    assert "garden_plots.manage" in {p["key"] for p in ok(admin_client.get("/api/modules"))["permissions_catalog"]}


@pytest.mark.usefixtures("garden_plots")
def test_only_staff_with_its_permission_get_in(anon_client):
    assert anon_client.get("/api/garden-plots").status_code == 401
    assert staff("permits.manage").get("/api/garden-plots").status_code == 403
    ok(staff("garden_plots.manage").get("/api/garden-plots"))


@pytest.mark.usefixtures("garden_plots")
def test_a_city_can_switch_it_off(admin_client):
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    assert admin_client.get("/api/garden-plots").status_code == 404
    assert "Garden Plots" not in _menus(admin_client)


def test_a_folder_must_be_named_after_its_module(garden_plots, monkeypatch):
    from app import modules
    from tests.support.modules import FOLDER

    monkeypatch.setattr(garden_plots, "id", "allotments")
    with pytest.raises(RuntimeError, match="garden_plots"):
        modules.find_modules([str(FOLDER)])
