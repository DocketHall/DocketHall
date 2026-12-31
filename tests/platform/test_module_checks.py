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

"""What a module supplies fits the shared code that uses it."""

from dataclasses import replace
import importlib

import pytest

from app import registry
from app.registry import module_checks
from app.setup import startup
from app.ai_assistant import catalog
from app.backup.offsite import BackupPolicyIn
from app.registry.module_parts import (
    Account, AccountList, AlertTopic, Alerts, AssistantTool, Billing, Files, PublicCard, PublicPage, PublicSection,
    PublicSite, StoredFiles,
)
from app.registry.payable import BillKind
from app.registry import CivicModule
from app.search.models import PerformanceOut, PerformanceSummaryOut

SHEDS = CivicModule(
    id="sheds", name="Sheds", description="Garden sheds.",
    backup_tables=[("sheds", ["id", "photo_key"], set(), True)],
    permissions=[{"key": "sheds.manage", "label": "Manage Sheds"}],
    features=[{"key": "rent", "label": "Rent", "description": "Rent out sheds.", "default": True}],
)
LIST = AccountList("sheds", lambda _page: [], lambda _sheds: {})


def _menu(**item):
    items = [{"section": "sheds", "label": "Sheds", "permission": "sheds.manage", **item}]
    return [{"id": "sheds", "label": "Sheds", "section_title": "Staff", "items": items}]


def _tool(**about):
    return [AssistantTool("list_sheds", "List the sheds.", ("sheds.manage",), **about)]


def _bill(**about):
    kind = {"module": "sheds", "label": "Shed", "number_prefix": "SH", "permission": "sheds.manage", "ledger_route": "sheds"}
    return Billing(bill_kinds=(BillKind("shed", **kind | about),))


@pytest.mark.parametrize(("change", "problem"), [
    ({"presets": {"startre": {"rent": True}}}, "there is no preset 'startre'"),
    ({"presets": {"starter": {}}}, "must set each of its switches, and no others: rent"),
    ({"presets": {"starter": {"rent": True, "sell": True}}}, "no others: sell"),
    ({"permissions": [*SHEDS.permissions, {"key": "billing.manage", "label": "Bill"}, {"key": "settings.manage", "label": "Set"}]},
     "belong to no single module: billing.manage, settings.manage"),
    ({"nav_groups": _menu(feature="rnet")}, "not in its features: rnet"),
    ({"assistant_tools": _tool(features=("sell",))}, "not in its features: sell"),
    ({"billing": _bill(late_fee_feature="late")}, "not in its features: late"),
    ({"alerts": Alerts(groups=("shed",))}, "need these permissions: shed.manage"),
    ({"alerts": Alerts(groups=("sheds",), chosen_with={"sheds": "sheds.alerts"})}, "need these permissions: sheds.alerts"),
    ({"assistant_tools": _tool(public_section=PublicSection("sheds", ("sheds.manage",)))}, "no module has these sections of the home page: sheds"),
    ({"billing": _bill(public_card="sheds")}, "not in its cards: sheds"),
    ({"billing": _bill(module="utilities")}, "name another module: shed"),
    ({"files": Files(stored=(StoredFiles("sheds", "plan_key", "Shed"),))}, "not in its backup_tables: sheds.plan_key"),
    ({"content_tables": ("shed_rentals",)}, "not in its backup_tables: shed_rentals"),
])
def test_a_module_that_contradicts_itself_is_refused(change, problem):
    assert module_checks.problems([SHEDS]) == []
    with pytest.raises(RuntimeError, match="The modules cannot be used:\n  sheds: ") as refused:
        module_checks.check([replace(SHEDS, **change)])
    assert problem in str(refused.value)


def test_an_assistant_tool_may_follow_the_section_of_another_module():
    barns = CivicModule(id="barns", name="Barns", description="Barns.", public=PublicSite(cards=(PublicCard("barns"),)))
    sheds = replace(SHEDS, assistant_tools=_tool(public_section=PublicSection("barns", ("sheds.manage",))))
    assert module_checks.problems([sheds, barns]) == []


def test_an_assistant_tool_may_follow_a_module_that_is_not_installed():
    sheds = replace(SHEDS, assistant_tools=_tool(public_section=PublicSection("barns", ("sheds.manage",), owner="barns")))
    assert module_checks.problems([sheds]) == []
    barns = CivicModule(id="barns", name="Barns", description="Barns.")
    assert "no module has these sections of the home page: barns" in module_checks.problems([sheds, barns])[0]


@pytest.mark.parametrize(("change", "what"), [
    ({"permissions": SHEDS.permissions}, "permission is named 'sheds.manage'"),
    ({"public": PublicSite(cards=(PublicCard("sheds"),))}, "section of the home page is named 'sheds'"),
    ({"account": Account(lists=(LIST,))}, "list on My Account is named 'sheds'"),
    ({"alerts": Alerts(topics=(AlertTopic("sheds", "Sheds", "New sheds.", "sheds.manage"),))}, "alert topic is named 'sheds'"),
    ({"assistant_tools": _tool()}, "assistant tool is named 'list_sheds'"),
    ({"files": Files(folders={"plans": "Plans"})}, "folder in storage is named 'plans'"),
])
def test_two_modules_cannot_supply_the_same_name(change, what):
    first = replace(SHEDS, public=PublicSite(page=PublicPage("Sheds", "Rent one.", "See them")))
    first = replace(first, **{key: value for key, value in change.items() if key != "public"})
    other = CivicModule(id="barns", name="Barns", description="Barns.", **change)
    assert module_checks.problems([first]) == []
    assert module_checks.problems([first, other]) == [f"sheds, barns: more than one {what}"]


def test_a_module_cannot_reuse_the_name_of_a_shared_assistant_tool(monkeypatch):
    catalog.refuse_modules_that_reuse_a_name()
    tool, = _tool()
    module = replace(SHEDS, assistant_tools=[tool, replace(tool, name="search_help")])
    monkeypatch.setitem(registry._REGISTERED, "sheds", module)
    with pytest.raises(RuntimeError, match="shared one: sheds: search_help$"):
        importlib.reload(startup)


def test_every_permission_that_is_asked_for_exists():
    modules = registry.get_all_registered_modules()
    assert module_checks.unknown_permissions(modules) == []
    wrong = replace(SHEDS, nav_groups=_menu(permission="sheds.mange"))
    assert module_checks.unknown_permissions([*modules, wrong]) == ["sheds: sheds.mange"]


def test_each_performance_report_is_in_the_public_answer():
    reports = [m.public.performance for m in registry.get_all_registered_modules() if m.public.performance]
    assert reports
    assert {report.key for report in reports} <= PerformanceOut.model_fields.keys()
    assert {report.summary_key for report in reports} <= PerformanceSummaryOut.model_fields.keys()


def test_a_city_can_set_the_years_for_each_kind_of_old_record():
    rules = [rule for m in registry.get_all_registered_modules() for rule in m.retention]
    assert rules
    assert {rule.setting for rule in rules} <= BackupPolicyIn.model_fields.keys()
