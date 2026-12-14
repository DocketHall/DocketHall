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

"""Regression tests for shared bounded types, bounded HTTP reader, and security_guard rules."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import security_guard  # noqa: E402


class SecurityGuardrailsTests(unittest.TestCase):
    def test_security_guard_passes_repo(self):
        self.assertEqual(security_guard.main(), 0)

    def test_security_guard_recognizes_bounded_types_and_flags_raw_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp)
            sample = app_dir / "sample_mod.py"
            sample.write_text(
                "from pydantic import BaseModel\n"
                "from .bounded_types import ShortStr, BoundedStrList\n"
                "class GoodIn(BaseModel):\n"
                "    name: ShortStr\n"
                "    tags: BoundedStrList\n"
                "class BadIn(BaseModel):\n"
                "    raw_note: str\n"
                "def bad_fn():\n"
                "    return get_raw_storage_client()\n",
                encoding="utf-8",
            )
            orig_api_app = security_guard.API_APP
            try:
                security_guard.API_APP = app_dir
                findings = security_guard.check_file(sample)
            finally:
                security_guard.API_APP = orig_api_app

            joined = "\n".join(findings)
            self.assertNotIn("GoodIn.name", joined)
            self.assertNotIn("GoodIn.tags", joined)
            self.assertIn("BadIn.raw_note", joined)
            self.assertIn("get_raw_storage_client()", joined)

    def test_route_allowlist_split_is_disjoint(self):
        from tests.test_route_auth_allowlist import (
            INLINE_AUTH_ROUTES,
            PUBLIC_AND_INLINE_AUTH_ROUTES,
            PUBLIC_ROUTES,
        )

        self.assertGreater(len(PUBLIC_ROUTES), 0)
        self.assertGreater(len(INLINE_AUTH_ROUTES), 0)
        self.assertEqual(PUBLIC_ROUTES & INLINE_AUTH_ROUTES, set())
        self.assertEqual(PUBLIC_ROUTES | INLINE_AUTH_ROUTES, PUBLIC_AND_INLINE_AUTH_ROUTES)

    def test_read_bounded_bytes(self):
        from api.app.external_search import read_bounded_bytes

        buf = io.BytesIO(b"hello world")
        self.assertEqual(read_bounded_bytes(buf, max_bytes=32), b"hello world")

        big = io.BytesIO(b"x" * 100)
        with self.assertRaises(ValueError):
            read_bounded_bytes(big, max_bytes=50)

    def test_bounded_types_enforce_max_length(self):
        try:
            from pydantic import BaseModel, ValidationError
        except ImportError:
            self.skipTest("pydantic not installed in host Python")

        from api.app.bounded_types import BoundedStrList, ShortStr

        class M(BaseModel):
            s: ShortStr
            items: BoundedStrList

        ok = M(s="ok", items=["a", "b"])
        self.assertEqual(ok.s, "ok")

        with self.assertRaises(ValidationError):
            M(s="x" * 200, items=[])

        with self.assertRaises(ValidationError):
            M(s="ok", items=["a"] * 101)
