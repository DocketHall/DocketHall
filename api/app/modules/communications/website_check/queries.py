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
"""The SQL behind the results of the website check."""
from __future__ import annotations

from datetime import datetime

from ....db.rows import Conn, Row


def results(conn: Conn) -> dict[str, Row]:
    rows = conn.execute("SELECT url, problem, failures, failed_since, checked_at FROM city_link_checks").fetchall()
    return {r["url"]: r for r in rows}


def save_result(conn: Conn, url: str, problem: str) -> None:
    """`failures` counts the looks in a row that found it broken."""
    conn.execute(
        "INSERT INTO city_link_checks (url, problem, failures, failed_since) "
        "VALUES (%(url)s, %(problem)s, (%(problem)s <> '')::int, CASE WHEN %(problem)s <> '' THEN now() END) "
        "ON CONFLICT (url) DO UPDATE SET problem = EXCLUDED.problem, checked_at = now(), "
        "failures = CASE WHEN EXCLUDED.problem = '' THEN 0 ELSE city_link_checks.failures + 1 END, "
        "failed_since = CASE WHEN EXCLUDED.problem = '' THEN NULL ELSE COALESCE(city_link_checks.failed_since, now()) END",
        {"url": url, "problem": problem},
    )


def forget_all_but(conn: Conn, urls: list[str], contents: list[str]) -> None:
    conn.execute("DELETE FROM city_link_checks WHERE NOT url = ANY(%s)", (urls,))
    conn.execute("DELETE FROM city_content_reviews WHERE NOT content = ANY(%s)", (contents,))


def reviews(conn: Conn) -> dict[str, datetime]:
    return {r["content"]: r["reviewed_at"] for r in conn.execute("SELECT content, reviewed_at FROM city_content_reviews").fetchall()}


def save_review(conn: Conn, content: str, username: str) -> None:
    conn.execute(
        "INSERT INTO city_content_reviews (content, reviewed_by) VALUES (%s, %s) "
        "ON CONFLICT (content) DO UPDATE SET reviewed_by = EXCLUDED.reviewed_by, reviewed_at = now()",
        (content, username),
    )
