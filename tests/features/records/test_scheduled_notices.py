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


"""Notices that publish themselves later, and records request numbers."""

import re

import pytest

from app.migrations import BASELINE_VERSION
from tests.support.payments import ok, sql

LATER = "2099-01-01T00:00:00Z"
EARLIER = "2020-01-01T00:00:00Z"


@pytest.fixture()
def publish(api_client):
    from app import notices

    return notices.run_scheduled_publishing


def _notice(admin, **fields):
    return ok(admin.post("/api/notices", json={"title": "Bid", "category": "bid", **fields}), 201)["id"]


def _shown(anon):
    return [n["id"] for n in ok(anon.get("/api/notices/public"))]


def _time_passes():
    sql("UPDATE city_notices SET publish_at = '2020-01-01', scheduled_publish_at = CASE WHEN scheduled_publish_at IS NULL THEN NULL "
        "ELSE '2020-01-01'::timestamptz END")


@pytest.mark.parametrize("scheduled_by", ["creating", "editing"])
def test_a_draft_with_a_date_is_published_once_when_that_date_comes(admin_client, anon_client, publish, scheduled_by):
    plan = {"is_published": False, "publish_at": LATER}
    number = _notice(admin_client, **(plan if scheduled_by == "creating" else {"is_published": False}))
    if scheduled_by == "editing":
        ok(admin_client.patch(f"/api/notices/{number}", json=plan))
    assert publish() == 0
    _time_passes()
    assert (publish(), _shown(anon_client)) == (1, [number])
    ok(admin_client.patch(f"/api/notices/{number}", json={"is_published": False}))
    assert (publish(), _shown(anon_client)) == (0, [])


def test_a_notice_taken_down_stays_down(admin_client, anon_client, publish):
    number = _notice(admin_client, publish_at=EARLIER)
    assert _shown(anon_client) == [number]
    ok(admin_client.patch(f"/api/notices/{number}", json={"is_published": False}))
    assert (publish(), _shown(anon_client)) == (0, [])


def test_a_draft_without_a_date_stays_a_draft(admin_client, publish):
    _notice(admin_client, is_published=False)
    _time_passes()
    assert publish() == 0


def test_an_older_database_gets_the_schedule_column(publish):
    from app import notices

    sql("ALTER TABLE city_notices DROP COLUMN scheduled_publish_at")
    sql("DELETE FROM schema_migrations WHERE version = %s", BASELINE_VERSION)
    notices.bootstrap()
    assert publish() == 0


def test_a_records_request_number_cannot_be_guessed(anon_client):
    for _ in range(2):
        ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Minutes"}), 201)
    numbers = sql("SELECT array_agg(request_number) FROM public_records_requests")[0]
    parts = [re.fullmatch(r"PRR-\d{4}-\d{4}-([0-9A-F]{12})", n) for n in numbers]
    assert all(parts)
    assert parts[0][1] != parts[1][1]
