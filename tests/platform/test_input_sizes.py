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

"""Every route limits how much text, and which numbers, it accepts."""

import json

import pytest
from fastapi.exceptions import RequestValidationError

from tests.support.platform import operations
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401

# Staff filters that take text of any length today. Do not add to this list.
UNLIMITED_FILTERS = """
    /api/agendas status
    /api/blog/comments status
    /api/blog/posts q status
    /api/calendar/reservations status
    /api/codification/admin q
    /api/complaints/work-orders status
    /api/payments/bills bill_type payment_status q
    /api/payments/reconciliation bill_type date_from date_to payment_status
    /api/payments/reconciliation.csv bill_type date_from date_to payment_status
    /api/pdf/remediation-requests status
    /api/permits/compliance-programs program_type q status
    /api/permits/contractors q status
    /api/permits/contractors/check license
    /api/permits/contractors/registered q
    /api/permits/inspections/queue inspector result
    /api/permits/link-candidates q
    /api/permits/parcels q
    /api/permits/parcels/profile address parcel_id
    /api/permits/surveys/lookup address parcel_id
"""
CHECKED_BY_HAND = {"POST /api/utilities/generate-bill line_items_override.[].amount"}  # a number or its text
BIGGEST_FORM_TEXT = 1_000_000  # longer parts of an upload form are refused before the app sees them


@pytest.fixture()
def routes(api_app, monkeypatch):
    monkeypatch.setenv("PLATFORM_ADMIN_TOKEN", "token")
    return operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")


def _nested(path, value):
    for part in reversed(path):
        value = [value] if part == "[]" else {part: value}
    return value


def _merge(into, other):
    if isinstance(into, dict) and isinstance(other, dict):
        for key, value in other.items():
            into[key] = _merge(into[key], value) if key in into else value
    elif isinstance(into, list) and isinstance(other, list):
        into[0] = _merge(into[0], other[0])
    return into


def _accepted(client, op, values):
    """Which of these {path in the body: value} the operation takes without complaint."""
    body = {}
    for path, value in values.items():
        body = _merge(body, _nested(path, value))
    headers = {"content-type": "application/json", "x-platform-token": "token"}
    try:
        res = op.send(client, content=json.dumps(body), headers=headers, json=None) if op.is_json else op.send(client, data=body)
        refusals = res.json()["detail"] if res.status_code == 422 else []
    except ValueError as exc:  # the refusal quotes the value, and JSON has no way to write infinity
        if not isinstance(exc.__cause__ or exc.__context__, RequestValidationError):
            raise
        refusals = (exc.__cause__ or exc.__context__).errors()
    # An error names the field, with list positions and the branch of a union in between.
    errors = [[p for p in e["loc"][1:] if isinstance(p, str)] for e in refusals]
    names = {path: [p for p in path if p != "[]"] for path in values}
    return [f"{op.name} {'.'.join(path)}" for path in values if not any(e[: len(names[path])] == names[path] for e in errors)]


def test_no_field_takes_text_without_limit(routes, admin_client):
    unlimited, accepted, checked = set(), [], 0
    for op in routes:
        texts = {p: s for p, s in op.fields() if s["type"] == "string" and not {"enum", "const", "format", "contentMediaType"} & set(s)}
        unlimited |= {f"{op.name} {'.'.join(p)}" for p, s in texts.items() if "maxLength" not in s}
        too_long = {p: "x" * (s["maxLength"] + 1) for p, s in texts.items()
                    if "maxLength" in s and (op.is_json or s["maxLength"] < BIGGEST_FORM_TEXT)}
        checked += len(too_long)
        if too_long:
            accepted += _accepted(admin_client, op, too_long)
    assert unlimited == CHECKED_BY_HAND
    assert accepted == []
    assert checked > 1000


def test_no_number_may_be_infinite_or_undefined(routes, admin_client):
    accepted, checked = [], 0
    for op in routes:
        numbers = [p for p, s in op.fields() if s["type"] == "number"]
        for value in (float("nan"), float("inf")):
            checked += len(numbers)
            if numbers:
                accepted += _accepted(admin_client, op, dict.fromkeys(numbers, value))
    assert accepted == []
    assert checked > 100


def test_coordinates_must_be_on_the_globe(routes, admin_client):
    accepted, checked = [], 0
    for op in routes:
        for side in (1, -1):
            off = {p: side * limit for p, _ in op.fields() for name, limit in (("latitude", 90.1), ("longitude", 180.1)) if p[-1:] == (name,)}
            checked += len(off)
            if off:
                accepted += _accepted(admin_client, op, off)
    assert accepted == []
    assert checked >= 16


def test_no_search_or_filter_takes_text_without_limit(routes, admin_client):
    known = {(line.split()[0], name) for line in UNLIMITED_FILTERS.strip().splitlines() for name in line.split()[1:]}
    known.add(("/api/ai/config", "provider"))
    accepted, checked = set(), 0
    for op in routes:
        texts = [p["name"] for p in op.parameters if p["in"] == "query" and op.takes_text(p["schema"])]
        checked += len(texts)
        if texts:
            res = op.send(admin_client, params={**op.query(), **dict.fromkeys(texts, "x" * 5000)}, headers={"x-platform-token": "token"})
            refused = {e["loc"][1] for e in res.json()["detail"]} if res.status_code == 422 else set()
            accepted |= {(op.path, name) for name in texts if name not in refused}
    assert accepted == known
    assert checked > 100


def test_a_renewal_list_looks_at_most_a_year_ahead(admin_client):
    assert admin_client.get("/api/permits/renewals/upcoming", params={"days": 365}).status_code == 200
    assert admin_client.get("/api/permits/renewals/upcoming", params={"days": 366}).status_code == 422
