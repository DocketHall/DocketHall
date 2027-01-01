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


"""City equipment: its history, tags that must differ, and maintenance orders made at the same moment."""

from datetime import timedelta

import pytest

from app.values.civic_time import city_today
from tests.support.complaints import audits, during
from tests.support.payments import ok, sql
from tests.support.questions import agree

URL = "/api/complaints/assets"


def make_asset(admin, **fields):
    return ok(admin.post(URL, json={"name": "Hydrant", **fields}), 201)


def test_changes_are_recorded(admin_client):
    number = make_asset(admin_client)["id"]
    ok(admin_client.patch(f"{URL}/{number}", json={"name": "Old hydrant"}))
    ok(agree(admin_client, "DELETE", f"{URL}/{number}"))
    assert audits("complaints.asset") == [
        ("admin", f"complaints.asset_{what}", "municipal_assets", str(number)) for what in ("create", "update", "delete")]


def test_an_asset_is_not_deleted_without_a_record_of_it(admin_client, monkeypatch):
    from app.modules.complaints import asset_inventory

    number = make_asset(admin_client)["id"]

    def fail(*_args, **_kwargs):
        raise RuntimeError("the audit log is unavailable")

    monkeypatch.setattr(asset_inventory, "record_audit", fail)
    with pytest.raises(RuntimeError):
        agree(admin_client, "DELETE", f"{URL}/{number}")
    assert sql("SELECT count(*) FROM municipal_assets WHERE id = %s", number) == (1,)


def test_two_assets_cannot_share_a_tag(admin_client):
    make_asset(admin_client, asset_tag="HYD-1")
    other = make_asset(admin_client, asset_tag="HYD-2")["id"]
    assert admin_client.post(URL, json={"name": "Copy", "asset_tag": "HYD-1"}).status_code == 409
    assert admin_client.patch(f"{URL}/{other}", json={"asset_tag": "HYD-1"}).status_code == 409
    assert sql("SELECT array_agg(asset_tag ORDER BY id) FROM municipal_assets") == (["HYD-1", "HYD-2"],)


def test_an_asset_someone_is_working_on_is_left_for_the_next_run(admin_client):
    busy, free = (make_asset(admin_client, maintenance_interval_days=1, last_maintained_at="2020-01-01")["id"] for _ in range(2))

    def run():
        return [o["asset_record_id"] for o in ok(admin_client.post(f"{URL}/generate-pm-orders"))["work_orders"]]

    assert during("SELECT 1 FROM municipal_assets WHERE id = %s FOR UPDATE", (busy,), run) == [[free]]
    assert run() == [busy]
    assert audits("complaints.pm") == [("admin", "complaints.pm_generate", "municipal_assets", "pm_batch")] * 2


def test_the_list_is_filtered_but_the_summary_counts_everything(admin_client):
    due = make_asset(admin_client, category="Water", maintenance_interval_days=1, last_maintained_at="2020-01-01")["id"]
    broken = make_asset(admin_client, category="Parks", status="out_of_service")["id"]
    for asked, ids in (({}, [broken, due]), ({"category": "water"}, [due]), ({"status": "OUT_OF_SERVICE"}, [broken]),
                       ({"due_only": True}, [due])):
        listed = ok(admin_client.get(URL, params=asked))
        assert [a["id"] for a in listed["items"]] == ids, asked
        assert listed["summary"] == {"total": 2, "operational": 1, "needs_attention": 1, "pm_due": 1, "pm_to_order": 1}


def test_fields_left_out_of_a_change_are_kept_and_a_date_can_be_cleared(admin_client):
    made = make_asset(admin_client, location="Oak Ave", installed_date="2020-01-01", warranty_expires="2030-01-01",
                      maintenance_interval_days=10)
    assert (made["asset_tag"], made["next_maintenance_due"]) == (f"AST-{made['id']:04d}", "2020-01-11")
    after = ok(admin_client.patch(f"{URL}/{made['id']}", json={"warranty_expires": "", "last_maintained_at": "2021-01-01", "asset_tag": " "}))
    assert after == {**made, "warranty_expires": "", "last_maintained_at": "2021-01-01", "next_maintenance_due": "2021-01-11",
                     "updated_at": after["updated_at"]}
    assert admin_client.patch(f"{URL}/999999", json={"name": "Lost"}).status_code == 404
    assert admin_client.patch(f"{URL}/{made['id']}", json={"installed_date": "soon"}).status_code == 400


def test_an_order_already_made_is_not_counted_as_still_to_make(admin_client):
    make_asset(admin_client, maintenance_interval_days=1, last_maintained_at="2020-01-01")

    def counts():
        summary = ok(admin_client.get(URL))["summary"]
        return summary["pm_due"], summary["pm_to_order"]

    assert counts() == (1, 1)
    ok(admin_client.post(f"{URL}/generate-pm-orders"))
    assert counts() == (1, 0)


def test_maintenance_cannot_be_recorded_as_done_in_the_future(admin_client):
    tomorrow = (city_today() + timedelta(days=1)).isoformat()
    refused = admin_client.post(URL, json={"name": "Pump", "last_maintained_at": tomorrow})
    assert refused.status_code == 400 and "future" in refused.text
    assert sql("SELECT count(*) FROM municipal_assets") == (0,)
    made = make_asset(admin_client, last_maintained_at=city_today().isoformat())["id"]
    assert admin_client.patch(f"{URL}/{made}", json={"last_maintained_at": tomorrow}).status_code == 400
    ok(admin_client.patch(f"{URL}/{made}", json={"last_maintained_at": city_today().isoformat()}))


def test_an_asset_cannot_be_installed_in_the_future(admin_client):
    today, tomorrow = (city_today() + timedelta(days=n) for n in (0, 1))
    made = make_asset(admin_client, installed_date=today.isoformat())["id"]
    for refused in (admin_client.post(URL, json={"name": "Pump", "installed_date": tomorrow.isoformat()}),
                    admin_client.patch(f"{URL}/{made}", json={"installed_date": tomorrow.isoformat()})):
        [problem] = refused.json()["detail"]
        assert (refused.status_code, problem["loc"][-1], problem["msg"]) == (
            400, "installed_date", "Installed Date cannot be a date in the future")
    assert sql("SELECT array_agg(installed_date) FROM municipal_assets") == ([today],)
