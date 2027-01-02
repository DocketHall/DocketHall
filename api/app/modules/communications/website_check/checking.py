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
"""Looks whether the addresses on the website still work.

An outside site is asked once a week, and every day while it fails. Only an answer that says so makes a link broken: many
sites refuse a program that they would show to a person, and those are left out of the report. The pages of this site are
looked up when the report is read.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, UTC
import socket
import urllib.error
import urllib.request

from ....db import pool
from ....db.rows import Conn
from ....messages.mail import email_base_url
from ....other_sites import http_client
from ....registry import get_enabled_modules
from . import queries
from .content import Content, public_content

_MOST_AT_ONCE = 200
_SIDE_BY_SIDE = 8
_GONE = {404: "The page was not found there (404)", 410: "The page was removed there (410)"}
NO_SUCH_SITE = "There is no website at this address"
NO_SUCH_PAGE = "This page is not on your website, or is not public now"


def on_this_site(url: str) -> str:
    """The path of an address of this site, or "" for another site."""
    base = (email_base_url() or "").rstrip("/")
    if base and url.startswith(f"{base}/"):
        url = url.removeprefix(base)
    return url if url.startswith("/") else ""


def problem_with(url: str) -> str:
    """What is wrong with an outside address, or "" when it works or the other site does not say."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "DocketHall-LinkCheck/1.0", "Accept": "*/*"})
        with http_client.public_urlopen(http_client.LINK_CHECK, request, max_redirects=5):
            return ""
    except urllib.error.HTTPError as exc:
        exc.close()
        return _GONE.get(exc.code, "")
    except ValueError as exc:
        reason = exc.__cause__
        return NO_SUCH_SITE if isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_NONAME else ""
    except Exception:  # noqa: BLE001 - whatever else another site does, it does not say that the page is gone
        return ""


def problem_here(conn: Conn, path: str) -> str:
    """What is wrong with a link to one thing on a page of this site, such as /notices/12. Other paths are not judged."""
    page, _, key = path.partition("?")[0].partition("#")[0].strip("/").partition("/")
    for module in get_enabled_modules():
        for card in module.public.cards:
            if key and card.id == page and card.preview:
                return "" if card.preview(conn, key) else NO_SUCH_PAGE
    return ""


def outside_addresses(contents: list[Content]) -> set[str]:
    return {url for content in contents for url in content.urls if not on_this_site(url)}


def check_some_links() -> None:
    """The daily job. No connection to the database is held while other sites are asked."""
    with pool.connection() as conn:
        contents = public_content(conn)
        urls = outside_addresses(contents)
        queries.forget_all_but(conn, sorted(urls), [content.name for content in contents])
        seen = queries.results(conn)
    week_ago = datetime.now(UTC) - timedelta(days=6, hours=12)
    never = datetime.min.replace(tzinfo=UTC)
    due = [url for url in urls if url not in seen or seen[url]["failures"] or seen[url]["checked_at"] < week_ago]
    due.sort(key=lambda url: (seen[url]["checked_at"] if url in seen else never, url))
    due = due[:_MOST_AT_ONCE]
    with ThreadPoolExecutor(max_workers=_SIDE_BY_SIDE) as workers:
        problems = list(workers.map(problem_with, due))
    with pool.connection() as conn:
        for url, problem in zip(due, problems, strict=True):
            queries.save_result(conn, url, problem)
