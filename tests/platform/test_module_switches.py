"""A feature that is switched off is gone: its routes, its listings and its place in every preset."""
from __future__ import annotations

import re

import pytest

from app.modules import find_modules
from app.registry import MODULE_PRESETS
from tests.support.payments import sql


def _switch(admin, module: str, feature: str, on: bool) -> None:
    res = admin.patch(f"/api/modules/admin/{module}", json={"features": {feature: on}})
    assert res.status_code == 200, res.text


GATED = [(m.id, f["key"], pattern) for m in find_modules() for f in m.features for pattern in f.get("routes", ())]


def _paths(app) -> list[str]:
    return [re.sub(r"\{[^}]+\}", "1", path) for path in app.openapi()["paths"]]


@pytest.mark.parametrize(("module", "feature", "pattern"), GATED)
def test_every_gated_pattern_still_matches_a_route(api_app, module, feature, pattern):
    assert any(re.search(pattern, p) for p in _paths(api_app)), f"nothing left to gate for {module}.{feature}"


@pytest.mark.parametrize(
    ("module", "feature", "path"),
    [
        ("agendas", "backlog", "/api/agendas/backlog"),
        ("agendas", "council_submissions", "/api/agendas/council/submissions"),
        ("reservations", "reservations", "/api/calendar/reservations"),
        ("reservations", "spot_reservations", "/api/calendar/spots/maps"),
        ("communications", "blog", "/api/blog/posts"),
        ("communications", "resources", "/api/directory/resources"),
        ("complaints", "work_orders", "/api/complaints/work-orders"),
        ("licensing", "contractors", "/api/permits/contractors"),
        ("licensing", "compliance_programs", "/api/permits/compliance-programs"),
        ("permits", "reports", "/api/permits/reports/summary"),
        ("records", "foia_requests", "/api/records/requests"),
    ],
)
def test_staff_routes_answer_only_while_their_feature_is_on(admin_client, module, feature, path):
    _switch(admin_client, module, feature, True)
    assert admin_client.get(path).status_code == 200
    _switch(admin_client, module, feature, False)
    assert admin_client.get(path).status_code == 404


@pytest.mark.parametrize(("category", "feature"), [("bid", "bids"), ("job", "jobs")])
def test_a_switched_off_notice_category_is_not_listed_or_accepted(admin_client, anon_client, category, feature):
    body = {"title": f"A {category}", "category": category, "summary": "s", "body": "b", "is_published": True}
    assert admin_client.post("/api/notices", json=body).status_code == 201
    _switch(admin_client, "communications", feature, False)

    assert [n for n in anon_client.get("/api/notices/public").json() if n["category"] == category] == []
    assert [n for n in admin_client.get("/api/notices").json() if n["category"] == category] == []
    assert admin_client.post("/api/notices", json=body).status_code == 404


def test_resources_leave_the_public_directory(admin_client, anon_client):
    assert admin_client.post("/api/directory/resources", json={"name": "Bait Shop"}).status_code == 201
    _switch(admin_client, "communications", "resources", False)
    assert anon_client.get("/api/directory/public").json()["resources"] == []


def test_facilities_leave_the_public_calendar(admin_client, anon_client):
    assert admin_client.post("/api/calendar/facilities", json={"name": "Town Hall"}).status_code == 201
    _switch(admin_client, "reservations", "reservations", False)
    assert anon_client.get("/api/calendar/public").json()["facilities"] == []


@pytest.mark.parametrize("preset", [p for p in MODULE_PRESETS if p != "full"])
def test_a_preset_states_every_switch_of_the_modules_it_turns_on(api_app, preset):
    from app.registry import get_all_registered_modules

    chosen = MODULE_PRESETS[preset]
    for module in get_all_registered_modules():
        if module.id in chosen["enabled_modules"]:
            declared = {f["key"] for f in module.features}
            assert declared <= set(chosen["features"].get(module.id, {})), f"{preset}: {module.id}"


def _first_start(sql, *, keep_calendar_row=None):
    """Start the registry again as an installation that has no rows, or only the calendar's."""
    from app import registry

    sql("DELETE FROM core_modules" + ("" if keep_calendar_row is None else " WHERE module_id <> 'calendar'"))
    if keep_calendar_row is not None:
        sql("UPDATE core_modules SET enabled = %s, features = %s::jsonb WHERE module_id = 'calendar'", *keep_calendar_row)
    registry.bootstrap()
    return registry.get_module_features("reservations"), registry.is_module_enabled("reservations")


def test_a_new_city_starts_with_the_optional_programs_off(api_app):
    features, enabled = _first_start(sql)
    assert enabled
    assert features == {"reservations": True, "programs": False, "spot_reservations": False}


@pytest.mark.parametrize("was_on", [True, False])
def test_an_existing_city_keeps_what_its_calendar_had(api_app, was_on):
    features, enabled = _first_start(sql, keep_calendar_row=(was_on, '{"reservations": false}'))
    assert enabled is was_on
    assert features == {"reservations": False, "programs": True, "spot_reservations": True}
