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

"""One request asks the database once which modules are on, and what the city's time zone is."""
import pytest
from app import registry
from app.db.request_memory import forget, once, one_request

from tests.support.payments import ok, sql
from tests.support.questions import agree


@pytest.fixture()
def asked(monkeypatch):
    """The queries for the switches of the modules and for the time zone."""
    from app.db import _Connection

    seen, run = [], _Connection.execute

    def execute(self, query, *args, **kwargs):
        text = query if isinstance(query, str) else query.as_string(None)
        seen.extend(name for name, words in {"modules": "FROM core_modules", "timezone": "SELECT city_timezone FROM site_settings"}.items() if words in text)
        return run(self, query, *args, **kwargs)

    monkeypatch.setattr(_Connection, "execute", execute)
    return seen


@pytest.mark.parametrize("path", ["/api/calendar/public", "/api/notifications/pending", "/api/permits/public/catalog", "/api/public/performance"])
def test_a_page_asks_once(admin_client, asked, path):
    ok(admin_client.get(path))
    assert len(asked) == len(set(asked)) > 0
    before = len(asked)
    ok(admin_client.get(path))
    assert len(asked) == 2 * before  # the next request asks again


def test_a_request_sees_its_own_change(admin_client):
    with one_request():
        assert registry.is_module_enabled("calendar")
        sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = 'calendar'")
        assert registry.is_module_enabled("calendar")  # somebody else's change shows in the next request
        forget("modules")
        assert not registry.is_module_enabled("calendar")


def test_switching_a_module_answers_with_the_new_state(admin_client):
    ok(agree(admin_client, "PATCH", "/api/modules/admin/calendar", json={"enabled": False}))
    assert not registry.is_module_enabled("calendar")


def test_an_answer_grows_old_in_a_long_request(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("app.db.request_memory.time.monotonic", lambda: now[0])
    answers = iter(range(9))
    with one_request():
        assert [once("n", lambda: next(answers)) for _ in range(2)] == [0, 0]
        now[0] += 6
        assert once("n", lambda: next(answers)) == 1
    assert [once("n", lambda: next(answers)) for _ in range(2)] == [2, 3]  # outside a request nothing is kept


def test_what_is_kept_belongs_to_one_city():
    from app.tenancy import tenant_context

    with one_request():
        with tenant_context("default", "public"):
            assert once("name", lambda: "first") == "first"
        with tenant_context("oakridge", "tenant_oakridge"):
            assert once("name", lambda: "second") == "second"
