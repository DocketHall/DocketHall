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

"""Fails the test in which any email, whoever caused it, links to the address the browser happened to use."""

import os
import re

_REQUEST_HOST = re.compile(r"https?://(?:localhost|127\.0\.0\.1|testserver)\b[^\s]*")


def request_host_links(text: str) -> list[str]:
    configured = os.environ.get("APP_BASE_URL", "").strip().rstrip("/")
    return [url for url in _REQUEST_HOST.findall(text) if not (configured and url.startswith(configured))]


def watch_email_links() -> None:
    from app.messages import outbox

    save = outbox.enqueue

    def watched(conn, kind, payload, **kwargs):
        wrong = request_host_links(str(payload.get("body", ""))) if kind == "email" else []
        assert not wrong, f"An email links to {wrong}, which is not APP_BASE_URL"
        return save(conn, kind, payload, **kwargs)

    outbox.enqueue = watched
