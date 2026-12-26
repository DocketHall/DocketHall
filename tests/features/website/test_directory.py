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

"""Directory."""

from __future__ import annotations

import unittest

import pytest

from tests.support.payments import sql


class DirectoryTests(unittest.TestCase):
    def test_directory_clean_optional_url(self):
        from app.modules.communications.directory.entries import clean_optional_url
        from fastapi import HTTPException

        self.assertEqual(clean_optional_url(""), "")
        self.assertEqual(clean_optional_url("https://example.com/info"), "https://example.com/info")
        self.assertEqual(clean_optional_url("http://example.com"), "http://example.com")

        for bad in (
            "https://",
            "https://example.com/has space",
            "https://example.com/" + "a" * 2050,
        ):
            with self.assertRaises(HTTPException):
                clean_optional_url(bad)

    def test_directory_email_validation(self):
        from app.modules.communications import directory

        with self.assertRaises(ValueError):
            directory.ContactIn(name="Test", email="not-an-email")
        with self.assertRaises(ValueError):
            directory.ResourcePatch(email="bad\x00@example.com")
        with self.assertRaises(ValueError):
            directory.BoardMemberIn(board_name="Planning", email="bad@@example.com")
        with self.assertRaises(ValueError):
            directory.LocationIn(name="Park", email="invalid")


SEATS = "/api/directory/boards"


@pytest.mark.parametrize(("seat", "field"), [
    ({}, "member_name"),
    ({"member_name": "  ", "seat_name": "Chair"}, "member_name"),
    ({"is_vacant": True}, "seat_name"),
])
def test_a_seat_says_who_holds_it_or_which_one_is_vacant(admin_client, seat, field):
    res = admin_client.post(SEATS, json={"board_name": "Planning", **seat})
    assert res.status_code == 400
    assert res.json()["detail"][0]["loc"] == ["body", field]
    assert admin_client.get(SEATS).json() == []


@pytest.mark.parametrize("seat", [
    {"member_name": "Pat Lee"}, {"seat_name": "Chair", "is_vacant": True}, {"member_name": "Pat Lee", "is_vacant": True},
])
def test_a_named_or_vacant_seat_is_added(admin_client, seat):
    assert admin_client.post(SEATS, json={"board_name": "Planning", **seat}).status_code < 300
    assert len(admin_client.get(SEATS).json()) == 1


@pytest.mark.parametrize(("before", "change"), [
    ({"member_name": "Pat Lee"}, {"member_name": ""}),
    ({"seat_name": "Chair", "is_vacant": True}, {"is_vacant": False}),
    ({"seat_name": "Chair", "is_vacant": True}, {"seat_name": ""}),
])
def test_a_change_cannot_leave_a_blank_seat(admin_client, before, change):
    made = admin_client.post(SEATS, json={"board_name": "Planning", **before}).json()
    assert admin_client.patch(f"{SEATS}/{made['id']}", json=change).status_code == 400
    [kept] = admin_client.get(SEATS).json()
    assert {k: kept[k] for k in before} == before


def test_a_blank_seat_from_before_can_still_be_moved_in_the_list(admin_client):
    sql("INSERT INTO city_board_members (board_name) VALUES ('Planning')")
    [seat] = admin_client.get(SEATS).json()
    assert admin_client.patch(f"{SEATS}/{seat['id']}", json={"sort_order": 3}).json()["sort_order"] == 3
