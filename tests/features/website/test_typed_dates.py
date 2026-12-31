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

"""Typed dates are read, and an end is held to its start, by one rule on every screen."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
import pytest

from app.values.dates import date_text, iso_date, parse_date, parse_optional_date, parse_optional_timestamp, read_date, require_order
from tests.support.payments import ok
from tests.support.website import picture


@pytest.mark.parametrize(("typed", "read"), [
    ("2026-08-16", date(2026, 8, 16)), ("8/16/2026", date(2026, 8, 16)), ("08-16-26", date(2026, 8, 16)), ("1/1/1800", date(1800, 1, 1)),
    ("1/2/99", date(2099, 1, 2)), ("1/2/0100", None), ("1/2/100", None),
])
def test_a_date_is_read_as_a_form_or_a_spreadsheet_writes_it(typed, read):
    if read is None:
        with pytest.raises(ValueError, match="year|expected"):
            read_date(typed)
    else:
        assert read_date(typed) == read


@pytest.mark.parametrize("typed", ["20260816", "2026-W33-7", "2026-8-16", "16/8/2026", "2026-02-30", "1799-12-31", "2026-08-16T10:00", "soon"])
def test_anything_else_is_not_a_date(typed):
    with pytest.raises(ValueError, match=r"."):
        iso_date(typed)
    with pytest.raises(HTTPException) as refused:
        parse_optional_date(f" {typed} ", "'{value}' is no date")
    assert (refused.value.status_code, refused.value.detail) == (400, f"'{typed}' is no date")


def test_the_refusal_names_the_field_when_the_form_has_one():
    with pytest.raises(HTTPException) as refused:
        parse_date(" ", "Enter the day", field="day")
    assert [(d["loc"][-1], d["msg"]) for d in refused.value.detail] == [("day", "Enter the day")]
    assert (date_text(" ", "x"), date_text(None, "x"), date_text("8/6/2026", "x"), iso_date(None)) == ("", "", "2026-08-06", "")


def test_a_time_without_a_zone_is_by_the_clock_it_was_typed_by():
    noon = "2026-08-16T12:00"
    assert parse_optional_timestamp(noon) == datetime(2026, 8, 16, 12, tzinfo=UTC)
    assert parse_optional_timestamp(noon, zone=ZoneInfo("America/Chicago")) == datetime(2026, 8, 16, 17, tzinfo=UTC)
    assert parse_optional_timestamp(f"{noon}Z", zone=ZoneInfo("America/Chicago")) == datetime(2026, 8, 16, 12, tzinfo=UTC)
    assert parse_optional_timestamp("  ") is None


def test_an_end_may_be_on_the_day_of_the_start_or_left_out():
    first = date(2026, 8, 16)
    for end in (first, None):
        require_order(first, end, "Too early", "end")
    require_order(None, first, "Too early", "end")
    with pytest.raises(HTTPException) as refused:
        require_order(first, date(2026, 8, 15), "Too early", "end")
    assert refused.value.detail[0]["msg"] == "Too early"


def _refused_for(response, field):
    assert response.status_code == 400, response.text
    assert [problem["loc"][-1] for problem in response.json()["detail"]] == [field]


def test_a_photo_cannot_be_hidden_before_it_is_shown(admin_client):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parade"}), 201)["id"]

    def add(**dates):
        return admin_client.post(
            f"/api/gallery/albums/{album}/photos", files={"file": ("a.png", picture("PNG"))}, data={"alt_text": "Band", **dates},
        )

    _refused_for(add(publish_at="2099-08-20T12:00", expires_at="2099-08-16"), "expires_at")
    _refused_for(add(expires_at="2020-08-16"), "expires_at")
    photo = f"/api/gallery/photos/{ok(add(publish_at='2099-08-20T12:00', expires_at='2099-08-20'), 201)['id']}"
    _refused_for(admin_client.patch(photo, json={"expires_at": "2099-08-19"}), "expires_at")
    _refused_for(admin_client.patch(photo, json={"publish_at": "2099-08-22T12:00"}), "expires_at")
    assert ok(admin_client.patch(photo, json={"caption": "Main Street"}))["expires_at"] == "2099-08-20"


def test_a_record_keeps_its_dates_as_dates(admin_client):
    made = ok(admin_client.post("/api/records", json={"title": "Lease", "effective_date": "12/1/2026", "expiration_date": "2027-01-02"}), 201)
    assert (made["effective_date"], made["expiration_date"]) == ("2026-12-01", "2027-01-02")
    assert admin_client.post("/api/records", json={"title": "Lease", "expiration_date": "20260816"}).status_code == 400
