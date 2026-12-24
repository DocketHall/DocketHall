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

"""Turn off every route that belongs to a switched-off feature.

A feature with routes of its own lists them in its module's ``features``. Data that shares a route
with something else (notice categories, directory resources, search results) is
filtered where it is read.
"""
from __future__ import annotations

from functools import cache
import re

from fastapi import HTTPException, Request

from .registry import feature_routes, is_feature_enabled

@cache
def _pattern(text: str) -> re.Pattern[str]:
    return re.compile(text)


def enforce_feature_switches(request: Request) -> None:
    path = request.scope["path"]
    for module, feature, pattern in feature_routes():
        if _pattern(pattern).search(path) and not is_feature_enabled(module, feature):
            raise HTTPException(status_code=404, detail=f'Feature "{feature}" in "{module}" is disabled')
