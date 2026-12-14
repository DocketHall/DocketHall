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

"""Unit tests for staged_object transactional storage helper."""

import io
import pathlib
import sys
import unittest
from unittest.mock import MagicMock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.storage import staged_object  # noqa: E402


class TestStagedObject(unittest.TestCase):
    def test_commits_without_removing_on_success(self):
        storage = MagicMock()
        buf = io.BytesIO(b"hello")
        with staged_object(storage, "bucket", "k/1.txt", buf, length=5, content_type="text/plain") as key:
            self.assertEqual(key, "k/1.txt")
        storage.put_object.assert_called_once_with(
            "bucket", "k/1.txt", buf, length=5, content_type="text/plain"
        )
        storage.remove_object.assert_not_called()

    def test_removes_object_on_exception_and_reraises(self):
        storage = MagicMock()
        buf = io.BytesIO(b"hello")
        with self.assertRaises(RuntimeError):
            with staged_object(storage, "bucket", "k/2.txt", buf, length=5, content_type="text/plain"):
                raise RuntimeError("db insert failed")
        storage.remove_object.assert_called_once_with("bucket", "k/2.txt")

    def test_reraises_original_exception_even_if_cleanup_fails(self):
        storage = MagicMock()
        storage.remove_object.side_effect = OSError("storage down")
        with self.assertRaisesRegex(RuntimeError, "db insert failed"):
            with staged_object(storage, "bucket", "k/3.txt", io.BytesIO(b"x"), length=1):
                raise RuntimeError("db insert failed")
        storage.remove_object.assert_called_once_with("bucket", "k/3.txt")


if __name__ == "__main__":
    unittest.main()
