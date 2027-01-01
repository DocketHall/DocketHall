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


import dataclasses

import pytest

from app.registry.module_parts import RetentionRule
from tests.features.backup.test_deleting_old_records import ALL, YEARS, keep_for
from tests.support.payments import ok, sql
from tests.support.questions import agree

POLICY, RUN = "/api/backup/policy", "/api/backup/run-retention"
OFF = {"retention_enabled": False, "retention_complaints_years": 0, "retention_foia_years": 0, "retention_audit_years": 0}


def _old_entries(count):
    sql(f"INSERT INTO core_audit_log (actor_username, action, target_type, target_id, summary, created_at) "
        f"SELECT 'clerk', 'test.old', 'x', n::text, '', now() - interval '{YEARS + 2} years' FROM generate_series(1, %s) n RETURNING 1", count)


@pytest.fixture
def two_old_entries(admin_client):
    keep_for(**OFF)
    _old_entries(2)


def _left():
    return sql("SELECT count(*) FROM core_audit_log WHERE action = 'test.old'")[0]


def test_switching_deletion_on_says_how_much_is_deleted(admin_client, two_old_entries):
    wish = {"retention_enabled": True, "retention_audit_years": YEARS}
    asked = admin_client.put(POLICY, json=wish)
    assert asked.status_code == 409 and "2 audit log entries" in asked.json()["detail"]
    assert _left() == 2 and not ok(admin_client.get(POLICY))["policy"]["retention_enabled"]
    ok(agree(admin_client, "PUT", POLICY, json=wish))
    assert ok(admin_client.get(POLICY))["policy"]["retention_enabled"] and _left() == 2


def test_running_it_now_says_how_much_is_deleted(admin_client, two_old_entries):
    keep_for(**ALL)
    asked = admin_client.post(RUN)
    assert asked.status_code == 409 and "2 audit log entries" in asked.json()["detail"] and _left() == 2
    ok(agree(admin_client, "POST", RUN))
    assert _left() == 0


@pytest.mark.parametrize(("change", "asks"), [
    ({"retention_foia_years": YEARS - 1}, True),
    ({"retention_foia_years": YEARS + 1}, False),
    ({"retention_foia_years": 0}, False),
    ({"retention_foia_years": YEARS}, False),
    ({"retention_enabled": False, "retention_foia_years": 1}, False),
    ({"retain_backups_count": 5}, False),
])
def test_only_a_change_that_deletes_more_asks(admin_client, change, asks):
    keep_for(**ALL)
    assert (admin_client.put(POLICY, json=change).status_code == 409) is asks


def test_a_period_that_was_off_asks_when_it_starts(admin_client):
    keep_for(**{**ALL, "retention_foia_years": 0})
    assert admin_client.put(POLICY, json={"retention_foia_years": 100}).status_code == 409


def test_a_restore_asks_only_about_an_archive_it_can_read(admin_client):
    def restore(data):
        return admin_client.post("/api/backup/import", files={"file": ("b.zip", data, "application/zip")})

    refused = restore(b"not an archive")
    assert refused.status_code == 400 and "not a valid .zip" in refused.json()["detail"]
    archive = admin_client.get("/api/backup/export").content
    keep_for(**ALL)
    asked = restore(archive)
    assert asked.status_code == 409 and asked.json()["question"]["title"] == "Replace everything with this archive?"
    assert ok(admin_client.get(POLICY))["policy"]["retention_foia_years"] == YEARS


def test_a_module_with_a_rule_of_its_own_asks_too():
    """What asks is read from the modules, so that a new one cannot start to delete without a question."""
    from app import registry
    from app.backup.old_records import deletes_more

    def years(number, on=True):
        return {"retention_enabled": on, "retention_plots_years": number}

    assert not deletes_more(years(5), years(0))
    rule = RetentionRule("retention_plots_years", "plots_pruned", "old plots", lambda conn, years: (0, []))
    module = dataclasses.replace(registry.get_all_registered_modules()[0], id="garden_plots", retention=[rule])
    with pytest.MonkeyPatch.context() as patched:
        patched.setitem(registry._REGISTERED, "garden_plots", module)
        assert deletes_more(years(5), years(0)) and deletes_more(years(5), years(6)) and deletes_more(years(5), years(5, on=False))
        assert not deletes_more(years(5), years(5)) and not deletes_more(years(0), years(5))
