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

from app import city_modules, registry, tenancy
from tests.support.integrations import audits, staff
from tests.support.modules import garden_plots_installed
from tests.support.payments import ok, sql
from tests.support.platform import another_city

MODULES = "/api/modules/admin"
SWITCH = f"{MODULES}/garden_plots"


@pytest.fixture()
def shipped(api_app, monkeypatch):
    """The module is in the app, but no city has been given it."""
    with garden_plots_installed(api_app, monkeypatch) as module:
        yield module


@pytest.fixture()
def garden_plots(shipped):
    """The module is in the app and this city has it."""
    assert city_modules.change("give", "garden_plots", "default") == "Given to default: garden_plots"
    return shipped


def _menus(client):
    return [group["label"] for module in ok(client.get("/api/modules"))["modules"] for group in module["nav_groups"]]


def _listed(client):
    return "garden_plots" in {m["id"] for m in ok(client.get(MODULES))}


@pytest.mark.usefixtures("shipped")
def test_a_city_without_it_sees_nothing_of_it(admin_client):
    assert admin_client.get("/api/garden-plots").status_code == 404
    assert "Garden Plots" not in _menus(admin_client)
    assert not _listed(admin_client)
    assert admin_client.patch(SWITCH, json={"enabled": True}).status_code == 404
    presets = {p["id"]: p["enabled_modules"] for p in ok(admin_client.get(f"{MODULES}/presets"))}
    assert "garden_plots" not in presets["full"]
    ok(admin_client.post(f"{MODULES}/preset", json={"preset": "full"}))
    assert not _listed(admin_client)


@pytest.mark.usefixtures("shipped")
def test_a_new_city_starts_without_it_but_a_demo_shows_it(api_app, monkeypatch):
    sql("DELETE FROM core_modules")
    registry.bootstrap()
    assert not registry.is_module_enabled("garden_plots")
    monkeypatch.setenv("DEMO_MODE", "true")
    registry.bootstrap()
    assert registry.is_module_enabled("garden_plots")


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


@pytest.mark.usefixtures("garden_plots")
def test_the_smaller_presets_leave_it_as_it_is(admin_client):
    ok(admin_client.post(f"{MODULES}/preset", json={"preset": "starter"}))
    ok(admin_client.get("/api/garden-plots"))


@pytest.mark.usefixtures("garden_plots")
def test_it_can_be_taken_away_and_each_change_is_logged(admin_client):
    assert city_modules.list_modules() == ["garden_plots: default"]
    assert city_modules.change("give", "garden_plots", "default").startswith("No change")
    assert city_modules.change("take", "garden_plots", "default") == "Taken from default: garden_plots"
    assert city_modules.list_modules() == ["garden_plots: no city"]
    assert not _listed(admin_client)
    assert audits("module.") == [
        ("server", "module.given", "modules", "garden_plots"), ("server", "module.taken", "modules", "garden_plots"),
    ]


@pytest.mark.usefixtures("shipped")
def test_only_the_named_city_gets_it(monkeypatch):
    with another_city(monkeypatch) as (slug, schema):
        city_modules.change("give", "garden_plots", slug)
        assert city_modules.list_modules() == [f"garden_plots: {slug}"]
        assert not registry.is_module_enabled("garden_plots")
        with tenancy.tenant_context(slug, schema):
            assert registry.is_module_enabled("garden_plots")


@pytest.mark.parametrize(("module", "city"), [("permits", "default"), ("no_such", "default"), ("garden_plots", "nowhere")])
@pytest.mark.usefixtures("shipped")
def test_a_wrong_module_or_city_is_refused(module, city):
    with pytest.raises(ValueError):
        city_modules.change("give", module, city)


def test_a_folder_must_be_named_after_its_module(garden_plots, monkeypatch):
    from app import modules
    from tests.support.modules import FOLDER

    monkeypatch.setattr(garden_plots, "id", "allotments")
    with pytest.raises(RuntimeError, match="garden_plots"):
        modules.find_modules([str(FOLDER)])
