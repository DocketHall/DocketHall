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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Unusual input to every route: it may be refused, but the app must not fail on it."""

import pytest

from tests.support.platform import MISSING_ID, operations
from tests.support.platform import outside_calls_blocked  # noqa: F401

NUL = "a\x00b"


@pytest.fixture()
def failures(api_app, admin_client, outside_calls_blocked):  # noqa: F811
    """Sends each request that `variants(operation)` gives, and lists the ones the app failed on."""
    def ask(variants, methods=("GET", "POST", "PUT", "PATCH", "DELETE"), times=1):
        failed, asked = {}, 0
        for op in operations(api_app, *methods):
            if op.path in ("/api/logout", "/api/backup/seed-demo"):
                continue
            for over in variants(op):
                for _ in range(times):
                    asked += 1
                    try:
                        op.send(admin_client, **over)
                    except Exception as exc:  # the test client passes on what a visitor would see as a server error
                        failed[op.name] = repr(exc)[:200]
        assert asked > 50
        return failed

    return ask


def _with(value, new):
    if isinstance(value, dict):
        return {key: _with(part, new) for key, part in value.items()}
    if isinstance(value, list):
        return [_with(part, new) for part in value]
    return new(value)


def _spoiled(value):
    if not isinstance(value, str):
        return value
    return value.replace("@", "\x00@") if "@" in value else NUL if value == "1" else value


def test_text_with_a_character_the_database_cannot_hold(failures):
    def variants(op):
        text = {p["name"]: NUL for p in op.parameters if p["in"] == "query" and op.takes_text(p["schema"])}
        if text:
            yield {"params": {**op.query(), **text}}
        if op.is_json:
            yield {"json": _with(op.full_body(), _spoiled)}
        elif op.body().get("data"):
            yield {"data": _with(op.body()["data"], _spoiled)}

    assert failures(variants) == {}


@pytest.mark.parametrize("wrong", [[], None, "x", {}, {"id": {"a": 1}}], ids=repr)
def test_a_body_of_the_wrong_shape(failures, wrong):
    assert failures(lambda op: [{"json": wrong}] if op.is_json else []) == {}


def test_a_value_of_the_wrong_kind(failures):
    def variants(op):
        body = op.full_body() if op.is_json else None
        for name in body if isinstance(body, dict) else []:  # one at a time, so no other refusal hides it
            for wrong in ({"a": [1]}, -1):
                yield {"json": {**op.body()["json"], name: wrong}}

    assert failures(variants) == {}


def test_a_reference_to_something_that_does_not_exist(failures):
    def variants(op):
        body = op.full_body() if op.is_json else {}
        for name in [n for n in body if n.endswith(("_id", "_ids"))] if isinstance(body, dict) else []:
            if isinstance(body[name], (int, list)):
                missing = [MISSING_ID] if isinstance(body[name], list) else MISSING_ID
                yield {"json": {**op.body()["json"], name: missing}}

    assert failures(variants) == {}


def test_the_same_request_twice(failures):
    assert failures(lambda op: [{}], methods=("POST", "PUT", "DELETE"), times=2) == {}
