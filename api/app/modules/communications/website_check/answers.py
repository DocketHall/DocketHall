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
"""What the website check answers. See ``app/answers/__init__.py``."""
from __future__ import annotations

from ....answers import Answer


class LinkPlaceOut(Answer):
    kind: str
    title: str
    # Where staff change it.
    path: str


class BrokenLinkOut(Answer):
    url: str
    problem: str
    # "" for a page of this site, which is looked up each time.
    since: str
    is_outside: bool
    places: list[LinkPlaceOut]


class OldContentOut(Answer):
    content: str
    kind: str
    title: str
    path: str
    last_looked_at: str


class WebsiteCheckOut(Answer):
    broken: list[BrokenLinkOut]
    old: list[OldContentOut]
    outside_links: int
    not_checked_yet: int


class CheckedLinkOut(Answer):
    problem: str


class ReviewedOut(Answer):
    content: str
