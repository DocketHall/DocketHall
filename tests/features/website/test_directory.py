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

from tests.support.paths import REPO

ROOT = REPO


class DirectoryTests(unittest.TestCase):
    def test_directory_clean_optional_url(self):
        from app.directory import _clean_optional_url
        from fastapi import HTTPException

        self.assertEqual(_clean_optional_url(""), "")
        self.assertEqual(_clean_optional_url("https://example.com/info"), "https://example.com/info")
        self.assertEqual(_clean_optional_url("http://example.com"), "http://example.com")

        for bad in (
            "https://",
            "https://example.com/has space",
            "https://example.com/" + "a" * 2050,
        ):
            with self.assertRaises(HTTPException):
                _clean_optional_url(bad)

    def test_directory_email_validation_and_sql_composition(self):
        from app import directory

        with self.assertRaises(ValueError):
            directory.ContactIn(name="Test", email="not-an-email")
        with self.assertRaises(ValueError):
            directory.ResourcePatch(email="bad\x00@example.com")
        with self.assertRaises(ValueError):
            directory.BoardMemberIn(board_name="Planning", email="bad@@example.com")
        with self.assertRaises(ValueError):
            directory.LocationIn(name="Park", email="invalid")

        src = (ROOT / "api" / "app" / "directory.py").read_text(encoding="utf-8")
        self.assertNotIn("RETURNING {_LOC_COLS}", src)
