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

from dataclasses import replace
import io
import zipfile

import pytest

from app import ai_assistant, background, city_modules, migrations, registry, storage, tenancy
from app.limits import rate_limit
from app.setup import startup
from app.ai_assistant import catalog
from app.db import pool
from app.registry.module_parts import EmbeddedFiles, Files, LinkPreview, PublicCard, ReadableCopy
from tests.support import assistant
from tests.support.backup import download_archive, restore
from tests.support.integrations import audits, staff
from tests.support.modules import garden_plots_installed
from tests.support.payments import ok, sql
from tests.support.platform import another_city
from tests.support.questions import agree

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


def _given():
    """Which city has the made-up module. The app's own modules of this kind are left out."""
    return [line for line in city_modules.list_modules() if line.startswith("garden_plots")]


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
    startup.bootstrap_tenant_schema("default", "public")
    assert not registry.is_module_enabled("garden_plots")
    monkeypatch.setenv("DEMO_MODE", "true")
    startup.bootstrap_tenant_schema("default", "public")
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
    assert _given() == ["garden_plots: default"]
    assert city_modules.change("give", "garden_plots", "default").startswith("No change")
    assert city_modules.change("take", "garden_plots", "default") == "Taken from default: garden_plots"
    assert _given() == ["garden_plots: no city"]
    assert not _listed(admin_client)
    assert audits("module.") == [
        ("server", "module.given", "modules", "garden_plots"), ("server", "module.taken", "modules", "garden_plots"),
    ]


@pytest.mark.usefixtures("shipped")
def test_only_the_named_city_gets_it(monkeypatch):
    with another_city(monkeypatch) as (slug, schema):
        city_modules.change("give", "garden_plots", slug)
        assert _given() == [f"garden_plots: {slug}"]
        with tenancy.tenant_context("default", "public"):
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


@pytest.mark.usefixtures("garden_plots")
def test_a_switch_turns_off_its_own_addresses(admin_client):
    ok(admin_client.get("/api/garden-plots/waitlist"))
    ok(admin_client.patch(SWITCH, json={"features": {"waitlist": False}}))
    assert admin_client.get("/api/garden-plots/waitlist").status_code == 404
    ok(admin_client.get("/api/garden-plots"))


@pytest.mark.usefixtures("garden_plots")
def test_its_public_page_and_search_results_close_with_it(admin_client, anon_client):
    def shown():
        pages = [(p["id"], p["label"]) for p in ok(anon_client.get("/api/modules/public"))["pages"]]
        found = [r["title"] for r in ok(anon_client.get("/api/public/search?q=rose"))["results"]]
        return pages, found

    assert shown() == ([("garden_plots", "Garden Plots")], ["Rose Lane"])
    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE site_settings SET home_hidden_cards = '[\"garden_plots\"]'")
    assert shown()[1] == []
    sql("UPDATE site_settings SET home_hidden_cards = '[]'")
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    assert shown() == ([], [])


@pytest.mark.usefixtures("garden_plots")
def test_residents_see_their_own_things_on_my_account(admin_client, applicant_client):
    def listed():
        return [m for m in ok(applicant_client.get("/api/my-account/summary"))["module_lists"] if m["id"] == "garden_plots"]

    [mine] = listed()
    assert (mine["label"], mine["items"][0]["title"]) == ("Garden Plots", "Rose Lane")
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    assert listed() == []


@pytest.mark.usefixtures("garden_plots")
def test_its_staff_are_told_what_waits_and_can_clear_it():
    def waiting(client):
        return [i["key"] for i in ok(client.get("/api/notifications/pending"))["items"] if i["key"].startswith("garden_plots-")]

    keeper = staff("garden_plots.manage")
    assert waiting(keeper) == ["garden_plots-1"]
    assert waiting(staff("permits.manage")) == []
    ok(keeper.post("/api/notifications/resolve", json={"item_key": "garden_plots-1"}))
    assert waiting(keeper) == []


@pytest.mark.usefixtures("garden_plots")
def test_its_late_work_is_listed_for_its_staff(admin_client):
    def late(client):
        return [(a["reference"], a["severity"]) for a in ok(client.get("/api/sla/alerts"))["alerts"]]

    def rules(client):
        return {r["rule_key"]: (r["label"], r["target_days"]) for r in ok(client.get("/api/sla/rules"))["rules"]}

    keeper = staff("garden_plots.manage")
    assert (late(keeper), rules(keeper)) == ([("PLOT-1", "overdue")], {"plot_weeding": ("Plots to Weed", 7)})
    assert late(staff("permits.manage")) == []
    ok(admin_client.patch("/api/sla/rules/plot_weeding", json={"target_days": 60}))
    assert late(admin_client) == []
    ok(admin_client.patch("/api/sla/rules/plot_weeding", json={"target_days": 7}))
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    assert late(admin_client) == []
    # A module made for one city is not shown at all while it is off.
    assert keeper.get("/api/sla/alerts").status_code == 403


@pytest.mark.usefixtures("shipped")
def test_a_city_without_it_has_no_rule_for_its_late_work(admin_client):
    assert "plot_weeding" not in {r["rule_key"] for r in ok(admin_client.get("/api/sla/rules"))["rules"]}
    assert admin_client.patch("/api/sla/rules/plot_weeding", json={"target_days": 5}).status_code == 404


def test_without_any_module_nothing_is_late(admin_client, monkeypatch):
    monkeypatch.setattr(registry, "_REGISTERED", {})
    assert ok(admin_client.get("/api/sla/rules")) == {"rules": []}
    assert ok(admin_client.get("/api/sla/alerts")) == {
        "summary": {"total": 0, "overdue": 0, "warning": 0, "by_rule": {}}, "alerts": [],
    }
    assert ok(agree(admin_client, "POST", "/api/sla/run-digest"))["sent"] is False


@pytest.mark.usefixtures("garden_plots")
def test_staff_choose_who_is_told_of_its_events(admin_client):
    rules = {"garden_plots_requested": {"extra_emails": "garden@example.com"}}
    saved = ok(admin_client.put("/api/integrations/notifications/garden_plots", json={"rules": rules}))
    assert saved["rules"]["garden_plots_requested"]["extra_emails"] == "garden@example.com"
    assert admin_client.get("/api/integrations/notifications/gallery").status_code == 404


def test_its_figures_topics_and_events_close_with_it(garden_plots, admin_client, anon_client):
    def shown():
        return [
            "Garden Plots Kept" in {m["label"] for m in ok(anon_client.get("/api/public/transparency"))["metrics"]},
            "garden_plots" in {t["id"] for t in ok(anon_client.get("/api/subscriptions/topics"))["topics"]},
            "garden_plot.requested" in {e["key"] for e in ok(admin_client.get("/api/integrations/webhooks"))["events"]},
        ]

    assert shown() == [True, True, True]
    assert registry.module_of_event("garden_plot.requested") == garden_plots.id
    assert registry.module_of_event("payment.succeeded") == ""
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    assert shown() == [False, False, False]


@pytest.mark.usefixtures("garden_plots")
def test_its_staff_may_write_to_the_people_who_signed_up():
    bulletin = {"topic": "garden_plots", "subject": "New plots", "body": "Three are free."}
    refused = staff("permits.manage").post("/api/subscriptions/bulletin", json=bulletin)
    assert refused.status_code == 403
    allowed = staff("garden_plots.manage").post("/api/subscriptions/bulletin", json=bulletin)
    assert (allowed.status_code, "SMTP" in allowed.json()["detail"]) == (400, True)


def test_links_to_it_are_previewed_until_it_is_hidden(garden_plots, anon_client, monkeypatch):
    def preview(conn, key):
        return LinkPreview(f"Plot {key}", "In bloom") if key == "7" else None

    cards = (PublicCard("garden_plots", preview=preview),)
    monkeypatch.setattr(garden_plots, "public", replace(garden_plots.public, cards=cards))
    assert "<h1>Plot 7 — " in anon_client.get("/api/public/share-card?path=/garden_plots/7").text
    assert "Plot 8" not in anon_client.get("/api/public/share-card?path=/garden_plots/8").text
    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE site_settings SET home_hidden_cards = '[\"garden_plots\"]'")
    assert "Plot 7" not in anon_client.get("/api/public/share-card?path=/garden_plots/7").text


def test_its_readable_copy_and_text_files_are_in_the_backup(garden_plots, admin_client, monkeypatch):
    storage.document_storage().put_object(storage.document_bucket(), "plots/a.txt", io.BytesIO(b"rose"), length=4)
    sql("INSERT INTO garden_plots (name) VALUES ('Rose Lane')")
    names = ReadableCopy(("garden_plots",), lambda tables: {"plots.txt": ", ".join(r["name"] for r in tables["garden_plots"])})
    monkeypatch.setattr(garden_plots, "readable_copy", names)
    in_text = EmbeddedFiles(find=lambda _conn: [], folders=("plots/",))
    monkeypatch.setattr(garden_plots, "files", Files(embedded=in_text))
    with zipfile.ZipFile(io.BytesIO(download_archive(admin_client))) as saved:
        assert saved.read("human/plots.txt") == b"Rose Lane"
        assert saved.read("files/plots/a.txt") == b"rose"


def test_its_jobs_run_while_it_is_on(garden_plots, admin_client):
    [counted] = {id(job): job.__globals__["counted"] for job in garden_plots.jobs.daily.values()}.values()
    background.run_daily_jobs_for_all_tenants()
    background.run_daily_jobs_for_all_tenants()
    assert len(counted) == 1
    background.run_minute_jobs_for_all_tenants()
    background.run_minute_jobs_for_all_tenants()
    background.run_queue_jobs_for_all_tenants()
    assert len(counted) == 4
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    background.run_minute_jobs_for_all_tenants()
    background.run_queue_jobs_for_all_tenants()
    assert len(counted) == 4


@pytest.mark.usefixtures("garden_plots")
def test_its_limits_apply():
    assert rate_limit.match_rate_limit_rule("GET", "/api/garden-plots/public/1") == ("/api/garden-plots/public", 7, 60)
    assert registry.public_upload_limit("/api/garden-plots/public/photo") == 5 * 1024 * 1024
    assert registry.public_upload_limit("/api/garden-plots") is None


@pytest.mark.parametrize(("method", "path", "limited"), [
    ("GET", "/api/garden-plots/public/7/photo", True),
    ("GET", "/api/garden-plots/public/7/photo/large", True),
    ("GET", "/api/garden-plots/public/7", False),
    ("GET", "/api/garden-plots/public//photo", False),
    ("GET", "/api/garden-plots/public/7/8/photo", False),
    ("POST", "/api/garden-plots/public/7/photo", False),
])
def test_a_limit_can_leave_out_an_id(monkeypatch, method, path, limited):
    rule = ("GET", "/api/garden-plots/public/*/photo", 5, 60)
    monkeypatch.setattr(rate_limit, "_RULES", [rule])
    assert rate_limit.match_rate_limit_rule(method, path) == (rule[1:] if limited else None)


def test_viewing_photos_does_not_use_up_likes():
    view = rate_limit.match_rate_limit_rule("GET", "/api/gallery/public/photos/9/image")
    like = rate_limit.match_rate_limit_rule("POST", "/api/gallery/public/photos/9/like")
    assert view and like
    assert (view[1:], like[1:]) == ((60, 60), (60, 60))
    assert view[0] != like[0]


@pytest.mark.usefixtures("garden_plots")
def test_the_assistant_offers_its_tools_to_its_staff(admin_client):
    keeper = assistant.staff("garden_plots.manage")
    offered = {tool["name"] for tool in catalog.allowed_tools_for_user(keeper)}
    assert {"list_garden_plots", "clear_garden_plot"} <= offered
    assert assistant.done("list_garden_plots", keeper)["plots"] == ["Rose Lane"]
    assert "permission" in assistant.refused("list_garden_plots", assistant.staff("permits.manage"))
    assert assistant.refused("list_garden_plots", {**keeper, "role": "public"})
    # A tool that changes something is only proposed until a person confirms it.
    assert catalog.is_read_only_tool("list_garden_plots")
    assert not catalog.is_read_only_tool("clear_garden_plot")
    assert ai_assistant.describe_proposed_action("clear_garden_plot", {"name": "Rose Lane"}).startswith("Clear plot Rose Lane")
    assistant.done("clear_garden_plot", keeper)
    assert audits("ai.clear") == [("clerk", "ai.clear_garden_plot", "ai_tool", "")]
    ok(admin_client.patch(SWITCH, json={"enabled": False}))
    assert "disabled" in assistant.refused("list_garden_plots", keeper)


def test_its_tables_are_made_and_changed_only_once(garden_plots, admin_client):
    recorded = "SELECT array_agg(version ORDER BY version) FROM schema_migrations WHERE version LIKE 'garden_plots:%%'"
    assert sql(recorded)[0] == ["garden_plots:0000", "garden_plots:0001"]
    sql("INSERT INTO garden_plots (name) VALUES ('Rose Lane')")
    startup.bootstrap_tenant_schema("default", "public")
    assert ok(admin_client.get("/api/garden-plots")) == [{"id": 1, "name": "Rose Lane", "size_sq_ft": 100}]


@pytest.mark.usefixtures("garden_plots")
def test_a_later_release_adds_only_what_is_new(monkeypatch):
    module = registry._REGISTERED["garden_plots"]
    added = migrations.Migration("0002", "plot_notes", "ALTER TABLE garden_plots ADD COLUMN notes TEXT NOT NULL DEFAULT ''")
    monkeypatch.setattr(module, "migrations", (*module.migrations, added))
    with pool.connection() as conn:
        assert migrations.apply_migrations(conn, registry.module_migrations()) == ["garden_plots:0002"]


@pytest.mark.usefixtures("garden_plots")
def test_a_backup_brings_back_its_data_and_who_has_it(admin_client):
    sql("INSERT INTO garden_plots (name, size_sq_ft) VALUES ('Rose Lane', 80)")
    saved = download_archive(admin_client)
    sql("DELETE FROM garden_plots")
    sql("DELETE FROM core_modules WHERE module_id = 'garden_plots'")
    restore(admin_client, saved)
    assert tuple(sql("SELECT name, size_sq_ft FROM garden_plots")) == ("Rose Lane", 80)
    assert registry.is_module_enabled("garden_plots")
