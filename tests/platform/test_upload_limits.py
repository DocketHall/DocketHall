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

"""Upload limits."""

from __future__ import annotations

import re
import unittest

from tests.support.paths import REPO

ROOT = REPO

def _location_for(path: str) -> str:
    """Body of the first regex location matching `path`, as nginx chooses it."""
    conf = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
    for pattern, body in re.findall(r"^location ~ (\S+) \{\n(.*?)^\}", conf, re.M | re.S):
        if re.search(pattern, path):
            return body
    return ""


class UploadLimitsTests(unittest.TestCase):
    def _assert_accepts(self, path: str, megabytes: int, zone: str) -> None:
        body = _location_for(path)
        size = re.search(r"client_max_body_size (\d+)m;", body)
        self.assertIsNotNone(size, f"{path} falls back to the proxy default size")
        self.assertGreater(int(size.group(1)), megabytes)
        self.assertIn(f"limit_req zone={zone} ", body)

    def test_complaint_evidence_up_to_the_app_limit(self) -> None:
        self._assert_accepts("/api/complaints/12/documents", 25, "public_api")

    def test_code_section_pdf_up_to_the_app_limit(self) -> None:
        self._assert_accepts("/api/codification/sections/12/pdf", 50, "heavy_pdf")

    def test_spot_attachments_up_to_the_app_limit(self) -> None:
        self._assert_accepts("/api/calendar/spots/public/orders/SPOT-12/details", 8, "spot_steps")
