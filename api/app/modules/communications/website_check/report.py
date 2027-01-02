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
"""The report of the website check, and what staff do about it."""
from __future__ import annotations

from datetime import datetime, timedelta, UTC

from . import checking, queries
from .content import Content, public_content
from ....audit import record_audit
from ....db import pool
from ....db.rows import Conn
from ....refusals import NotFound

OLD_AFTER = timedelta(days=365)
# One failure may be a bad moment of the other site. It is asked again the next day before staff hear of it.
_SURE_AFTER = 2


def _broken(conn: Conn, contents: list[Content]) -> list[dict]:
    seen = queries.results(conn)
    places: dict[str, list[Content]] = {}
    for content in contents:
        for url in content.urls:
            places.setdefault(url, []).append(content)
    found = []
    for url, where in sorted(places.items()):
        path, result = checking.on_this_site(url), seen.get(url)
        if path:
            problem, since = checking.problem_here(conn, path), None
        elif result and result["failures"] >= _SURE_AFTER:
            problem, since = result["problem"], result["failed_since"]
        else:
            continue
        if problem:
            found.append({
                "url": url, "problem": problem, "since": since.isoformat() if since else "", "is_outside": not path,
                "places": [{"kind": c.kind, "title": c.title, "path": c.path} for c in where],
            })
    return found


def _old(conn: Conn, contents: list[Content]) -> list[dict]:
    reviews, limit = queries.reviews(conn), datetime.now(UTC) - OLD_AFTER
    looked_at = [(max(c.changed_at, reviews.get(c.name, c.changed_at)), c) for c in contents if c.changed_at]
    return [
        {"content": c.name, "kind": c.kind, "title": c.title, "path": c.path, "last_looked_at": when.isoformat()}
        for when, c in sorted(looked_at, key=lambda pair: (pair[0], pair[1].name)) if when < limit
    ]


def report() -> dict:
    with pool.connection() as conn:
        contents = public_content(conn)
        outside, seen = checking.outside_addresses(contents), queries.results(conn)
        return {
            "broken": _broken(conn, contents), "old": _old(conn, contents),
            "outside_links": len(outside), "not_checked_yet": len(outside - seen.keys()),
        }


def check_again(url: str) -> dict:
    """Only an address that is on the website now: this is no way to ask other sites for anything else."""
    with pool.connection() as conn:
        # The address that is asked comes from the website, never from the request.
        found = next((there for there in checking.outside_addresses(public_content(conn)) if there == url), None)
    if found is None:
        raise NotFound("This link is not on the website any more")
    problem = checking.problem_with(found)
    with pool.connection() as conn:
        queries.save_result(conn, found, problem)
    return {"problem": problem}


def still_right(name: str, actor: str) -> dict:
    with pool.connection() as conn:
        content = next((c for c in public_content(conn) if c.name == name and c.changed_at), None)
        if not content:
            raise NotFound("This is not on the website any more")
        queries.save_review(conn, name, actor)
        record_audit(actor, "website.reviewed", "city_content_reviews", name, f"Said that the {content.kind} '{content.title}' is still right", conn=conn)
    return {"content": name}
