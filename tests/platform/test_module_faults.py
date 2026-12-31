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

"""A module that fails is left out of the shared pages; the other modules' parts still show."""

from dataclasses import replace

import pytest

from app import city_modules, registry
from app.registry import module_answers
from app.registry.module_parts import Account, AccountList, BellItems, PublicCard
from tests.support.modules import garden_plots_installed
from tests.support.payments import ok, sql


@pytest.fixture()
def alerts(monkeypatch):
    sent = []
    monkeypatch.setattr(module_answers.observability, "send_error_alert", lambda error, path: sent.append((error, path)))
    return sent


@pytest.fixture()
def broken(api_app, monkeypatch, alerts):
    """A module whose every part asks for a table that does not exist, ahead of all the others."""
    def read(conn):
        conn.execute("SELECT 1 FROM no_such_table")

    with garden_plots_installed(api_app, monkeypatch) as module:
        city_modules.change("give", module.id, "default")
        module.position = 0
        ordered = dict(sorted(registry._REGISTERED.items(), key=lambda entry: entry[1].position))
        monkeypatch.setattr(registry, "_REGISTERED", ordered)
        module.public = replace(
            module.public, search=lambda conn, _like: read(conn), figures=read,
            cards=(PublicCard(module.id, preview=lambda conn, _key: read(conn)),),
        )
        module.account = Account(items=lambda page: read(page.conn))
        waiting = BellItems(lambda bell: bell.cur.execute("SELECT 1 FROM no_such_table"))
        module.alerts = replace(module.alerts, bell=waiting)
        yield module


def test_search_still_finds_what_other_modules_have(broken, anon_client, alerts):
    sql("INSERT INTO city_notices (title) VALUES ('Rose Lane closed')")
    found = ok(anon_client.get("/api/public/search", params={"q": "rose lane"}))["results"]
    assert [hit["title"] for hit in found] == ["Rose Lane closed"]
    assert alerts == [("UndefinedTable", "search results of the garden_plots module")]


def test_the_transparency_page_keeps_the_other_figures(broken, anon_client, alerts):
    assert ok(anon_client.get("/api/public/transparency"))["metrics"]
    assert alerts == [("UndefinedTable", "public figures of the garden_plots module")]


def test_a_link_is_previewed_with_the_citys_own_text(broken, anon_client, alerts):
    page = anon_client.get("/api/public/share-card", params={"path": "/garden_plots/1"})
    assert page.status_code == 200 and "Public Portal" in page.text
    assert alerts == [("UndefinedTable", "link preview of the garden_plots module")]


def test_the_bell_still_rings_for_other_modules(broken, admin_client, alerts):
    sql("INSERT INTO complaints (complaint_number, status) VALUES ('C-1', 'submitted')")
    keys = [item["key"] for item in ok(admin_client.get("/api/notifications/pending"))["items"]]
    assert any(key.startswith("complaint") for key in keys), keys
    assert ("UndefinedTable", "action items of the garden_plots module") in alerts


def test_my_account_says_what_is_missing(broken, applicant_client):
    summary = ok(applicant_client.get("/api/my-account/summary"))
    assert summary["unavailable"] == [broken.name]
    assert summary["permits"] == [] and summary["counts"]["total_permits"] == 0
    assert {"id": broken.id, "label": broken.name, "items": []} in summary["module_lists"]


def test_my_account_survives_totals_that_fail(broken, applicant_client):
    broken.account = Account(lists=(AccountList("plots", lambda _page: [], lambda plots: plots["no such total"]),))
    assert ok(applicant_client.get("/api/my-account/summary"))["unavailable"] == [broken.name]


def test_nothing_is_missing_when_all_is_well(applicant_client):
    assert ok(applicant_client.get("/api/my-account/summary"))["unavailable"] == []
