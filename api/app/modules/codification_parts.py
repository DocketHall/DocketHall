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


"""What the city code adds to the public search."""
import re

from ..codification.published import VISIBLE_SECTIONS_CTE
from ..rows import Conn

IMAGE_FOLDER = "codification/images/"
_IMAGE_LINK = re.compile(r"/api/codification/images/(\d+)/([a-f0-9]{12}\.(?:png|jpg|gif|webp))")


def search(conn: Conn, like: str) -> list[dict]:
    """Published code sections."""
    results: list[dict] = []
    for r in conn.execute(
        f"{VISIBLE_SECTIONS_CTE}"
        "SELECT section_number, title FROM vis "
        "WHERE (section_number ILIKE %s OR title ILIKE %s OR body ILIKE %s) "
        "ORDER BY sort_order ASC, section_number ASC LIMIT 6",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "codification",
            "module_label": "City Code",
            "title": f"§ {r['section_number']} — {r['title']}",
            "subtitle": "Municipal Code Section",
            "tab": "codification",
            "slug": str(r["section_number"]),
        })
    return results


def embedded_files(conn: Conn) -> list[tuple[str, str]]:
    """Pictures in the text of sections, and in the earlier text kept as their history."""
    files: list[tuple[str, str]] = []
    for r in conn.execute(
        "SELECT id, section_number, body FROM code_sections WHERE body LIKE '%/api/codification/images/%'"
    ).fetchall():
        label = f"City Code §{r['section_number'] or r['id']} inline image"
        files += [(f"{IMAGE_FOLDER}{section}/{name}", label) for section, name in _IMAGE_LINK.findall(r["body"] or "")]
    for r in conn.execute(
        "SELECT section_id, previous_body, new_body FROM code_revisions "
        "WHERE previous_body LIKE '%/api/codification/images/%' OR new_body LIKE '%/api/codification/images/%'"
    ).fetchall():
        label = f"City Code revision history (section #{r['section_id']})"
        for text in (r["previous_body"] or "", r["new_body"] or ""):
            files += [(f"{IMAGE_FOLDER}{section}/{name}", label) for section, name in _IMAGE_LINK.findall(text)]
    return files
