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

import pytest
from tests.support.nginx import read_nginx_config

from app.storage import file_types

from tests.support.paths import REPO
from tests.support.platform import operations
from tests.support.uploads import ROUTES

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


MIB = 1024 * 1024
# Bodies that are not files but can pass 1 MiB: a whole City Code, and a document rewritten as a web page.
LARGE_JSON = ("/api/codification/import-tree", "/api/pdf/companions/records/1")


def _location(conf: str, path: str) -> str:
    """What applies to `path`, as nginx chooses it: an exact location, else the first expression that matches."""
    blocks = re.findall(r"^\s*location (=|~) (\S+) \{(.*?)^\s*\}", conf, re.S | re.M)
    exact = [body for kind, where, body in blocks if kind == "=" and where == path]
    matching = [body for kind, where, body in blocks if kind == "~" and re.search(where, path)]
    return (exact + matching + [""])[0]


def _size(text: str) -> int | None:
    found = re.search(r"client_max_body_size (\d+)([km]);", text)
    return int(found[1]) * (MIB if found[2] == "m" else 1024) if found else None


def _file_uploads(app) -> dict[str, int]:
    """The address of each, and the largest file that it takes."""
    kinds = {f"{route}_api_": getattr(file_types, kind).max_bytes for route, kind in ROUTES.items()}
    return {
        re.sub(r"\{[^}]+\}", "1", op.path): next((size for name, size in kinds.items() if op.spec["operationId"].startswith(name)), 0)
        for op in operations(app, "POST", "PUT", "PATCH")
        if "multipart/form-data" in op.spec.get("requestBody", {}).get("content", {})
    }


def test_every_upload_passes_the_web_server_and_is_not_held_there(api_app):
    conf = read_nginx_config("web/nginx.conf")
    uploads = _file_uploads(api_app)
    assert sum(1 for size in uploads.values() if size) == len(ROUTES)
    for path, size in {**uploads, **dict.fromkeys(LARGE_JSON, 50 * MIB)}.items():
        location = _location(conf, path)
        assert (_size(location) or 0) > size, path
        assert "proxy_request_buffering off;" in location, path


@pytest.mark.parametrize("name", ("web/nginx.conf", "web/nginx.demo.conf"))
def test_the_web_server_holds_only_small_bodies_and_a_limited_number(name):
    conf = read_nginx_config(name)
    server = re.sub(r"^    location .*?^    \}|^location .*?^\}", "", conf, flags=re.S | re.M)
    assert _size(server) == MIB
    assert "limit_conn body_conn " in server
    for body in re.findall(r"^\s*location [^\n]*\{(.*?)^\s*\}", conf, re.S | re.M):
        assert (_size(body) or 0) <= MIB or "proxy_request_buffering off;" in body, body
