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

"""The numbers written to the log every few minutes."""

from contextlib import contextmanager
import json
import logging

import pytest

from app import tenancy
from app.monitoring import metrics
from tests.support.rows import row

CITIES = {"elm": (1, 2, 0), "oak": None, "ash": (0, 3, 4)}


@pytest.fixture
def log(monkeypatch, caplog):
    """The numbers of each city in CITIES, where a city without any cannot be read."""

    class Pool:
        @contextmanager
        def connection(self):
            yield self

        def execute(self, _query):
            if CITIES[tenancy.get_current_tenant_slug()] is None:
                raise RuntimeError("relation core_outbox does not exist")
            return self

        def fetchone(self):
            return row(**dict(zip(("jobs", "waiting", "failed"), CITIES[tenancy.get_current_tenant_slug()], strict=True)))

        def get_stats(self):
            return {}

    monkeypatch.setattr(metrics, "pool", Pool())
    monkeypatch.setattr(tenancy, "all_cities", lambda: [(slug, f"tenant_{slug}") for slug in CITIES])
    caplog.set_level(logging.INFO, logger="app.monitoring.metrics")
    return caplog


def test_a_city_that_cannot_be_read_leaves_the_numbers_of_the_others(log):
    metrics.log_snapshot(requests=False)
    warning, numbers = log.records
    assert warning.getMessage().endswith("for tenant oak")
    counted = json.loads(numbers.getMessage().removeprefix("metrics "))
    del counted["db_pool"]
    assert counted == {"failed_jobs": 1, "messages_waiting": 5, "messages_failed": 4, "cities_not_counted": 1}
