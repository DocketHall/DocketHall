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

"""A test that forgot to ask for the database fails in any order, not only when it is the first of its process."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from psycopg_pool import PoolClosed

from tests.support.payments import sql


def _refusal() -> str:
    with pytest.raises(PoolClosed) as refused:
        sql("SELECT 1")
    return str(refused.value)


@pytest.fixture(scope="module")
def refused_to_the_module():
    return _refusal()


def test_a_test_that_did_not_ask_is_refused():
    assert _refusal().startswith("Ask for `api_client`: ")


@pytest.fixture(scope="class")
def refused_to_the_class():
    return _refusal()


class TestInAClass:
    def test_the_fixtures_of_a_module_and_a_class_are_refused_too(self, refused_to_the_module, refused_to_the_class):
        assert "TestInAClass" in refused_to_the_class
        assert "Ask for `api_client`" in refused_to_the_module


def test_one_that_asked_is_given_a_connection(api_client):
    assert sql("SELECT 1 AS one")["one"] == 1


def test_one_may_put_something_else_in_the_place_of_the_pool(monkeypatch):
    from app import db

    answer = SimpleNamespace(fetchone=lambda: {"one": 1}, description=True)
    conn = SimpleNamespace(execute=lambda *_: answer, schema="public", autocommit=True)
    monkeypatch.setattr(db, "_raw_pool", SimpleNamespace(connection=lambda: nullcontext(conn)))
    assert sql("SELECT 1 AS one") == {"one": 1}
