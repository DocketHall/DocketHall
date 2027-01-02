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
"""What the public can read on the website now, with the addresses in it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re

from ....db.rows import Conn
from ....registry import is_feature_enabled
from ....site_settings.general import get_preferences_branding
from ....values.web_addresses import is_web_address
from ..blog.queries import PUBLIC_POSTS
from ..notices.queries import PUBLIC_NOTICES

# A link in the text of a page, as RichTextContent.tsx shows it, or an address written out.
_LINK = re.compile(r"\]\(\s*([^)\s]+)\s*\)|(https?://[^\s<>\"'()\[\]]+)")


@dataclass(frozen=True)
class Content:
    """One page, answer or entry of a list."""

    # The name of its form, as in the address `?edit=page-12`.
    name: str
    kind: str
    title: str
    # Where staff change it.
    path: str
    urls: frozenset[str]
    # None for what belongs to its day, such as a news item. That does not get old.
    changed_at: datetime | None = field(default=None)


def addresses_in(text: str) -> frozenset[str]:
    """The web addresses and the pages of this site that a text links to."""
    found = (link or written.rstrip(".,;:!?") for link, written in _LINK.findall(text))
    return frozenset(url for url in found if is_web_address(url, or_page=True))


# The name of the form, what it is called, the screen that has it, whether it gets old, and its public rows.
_LISTS = (
    ("page", "City page", "/app/pages-manage/pages?edit=page-{id}", True,
     "SELECT id, title, concat_ws(' ', summary, body) AS text, '' AS url, updated_at FROM city_pages WHERE is_public"),
    ("link", "Quick link", "/app/pages-manage/links?edit=link-{id}", False,
     "SELECT id, label AS title, '' AS text, url, created_at AS updated_at FROM city_quick_links WHERE is_public"),
    ("faq", "FAQ", "/app/directory-manage/faqs?edit=faq-{id}", True,
     "SELECT id, question AS title, answer AS text, '' AS url, updated_at FROM city_faqs WHERE is_public"),
    ("location", "Location", "/app/directory-manage/locations?edit=location-{id}", True,
     "SELECT id, name AS title, description AS text, website_url AS url, updated_at FROM city_locations WHERE is_public"),
    ("notice", "Notice", "/app/notices-manage/{id}", False,
     "SELECT id, title, concat_ws(' ', summary, body) AS text, attachment_url AS url, updated_at FROM city_notices "
     f"WHERE {PUBLIC_NOTICES}"),
)
_RESOURCES = (
    "resource", "Community resource", "/app/directory-manage/resources?edit=resource-{id}", True,
    "SELECT id, name AS title, description AS text, website_url AS url, updated_at FROM city_community_resources WHERE is_public",
)
_POSTS = (
    "post", "Blog article", "/app/blog-manage/posts/{id}", False,
    "SELECT p.id, p.title, concat_ws(' ', p.lead_in, p.body) AS text, '' AS url, p.updated_at FROM blog_posts p "
    f"JOIN blog_categories c ON c.id = p.category_id WHERE {PUBLIC_POSTS}",
)


def _footer_and_alert() -> Content:
    settings = get_preferences_branding()
    shown = [settings["city_website_url"], settings["directory_url"]]
    if settings["alert_enabled"]:
        shown.append(settings["alert_link_url"])
    return Content(
        "settings", "City settings", "Footer and alert", "/app/preferences-general",
        frozenset(url for url in shown if url and is_web_address(url, or_page=True)),
    )


def public_content(conn: Conn) -> list[Content]:
    lists = [*_LISTS]
    if is_feature_enabled("communications", "resources"):
        lists.append(_RESOURCES)
    if is_feature_enabled("communications", "blog"):
        lists.append(_POSTS)
    found = []
    for name, kind, path, gets_old, rows in lists:
        for r in conn.execute(rows).fetchall():
            urls = addresses_in(r["text"]) | ({r["url"]} if r["url"] else set())
            found.append(Content(f"{name}-{r['id']}", kind, r["title"], path.format(id=r["id"]), urls, r["updated_at"] if gets_old else None))
    return [*found, _footer_and_alert()]
