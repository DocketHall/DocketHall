"""One module may use what another offers, and carries on when that module is off or missing."""

import inspect

import pytest

from app import city_modules, registry
from app.registry import offers
from tests.support.modules import garden_plots_installed, leave_out
from tests.support.payments import turn_off


@pytest.fixture()
def plot_names(api_app, monkeypatch):
    """The kind of offer the made-up module makes. No city has the module yet."""
    with garden_plots_installed(api_app, monkeypatch):
        from app.modules.garden_plots.parts import PlotNames

        yield PlotNames


def test_an_offer_is_found_while_its_module_is_on(plot_names):
    assert registry.find_offer(plot_names) is None
    city_modules.change("give", "garden_plots", "default")
    offer = registry.find_offer(plot_names)
    assert offer and offer.names() == ["Rose Lane"]
    turn_off("garden_plots")
    assert registry.find_offer(plot_names) is None
    assert registry.find_offer(plot_names, even_if_off=True) is offer


def test_nothing_is_found_once_the_module_is_gone(plot_names, monkeypatch):
    city_modules.change("give", "garden_plots", "default")
    leave_out(monkeypatch, "garden_plots")
    assert registry.find_offer(plot_names) is None
    assert registry.find_offer(plot_names, even_if_off=True) is None


@pytest.mark.usefixtures("api_app")
def test_each_kind_comes_from_one_module_and_is_in_the_shared_file():
    kinds = [type(offer) for module in registry.get_all_registered_modules() for offer in module.offers]
    alone = [kind for kind in kinds if not kind.from_several]
    assert len(alone) == len(set(alone)), "Two modules offer the same thing, so only the first would be used"
    shared = {kind for _, kind in inspect.getmembers(offers, inspect.isclass) if issubclass(kind, offers.Offer)}
    assert set(kinds) <= shared
