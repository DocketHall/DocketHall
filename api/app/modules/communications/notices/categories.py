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


"""Kinds of notice that a feature switch turns off."""

from fastapi import HTTPException

from ....registry import is_feature_enabled

_NOTICE_CATEGORY_FEATURES = {"bid": "bids", "job": "jobs"}


def off_notice_categories() -> list[str]:
    return [c for c, f in _NOTICE_CATEGORY_FEATURES.items() if not is_feature_enabled("communications", f)]


def require_notice_category(category: str) -> None:
    if category in off_notice_categories():
        raise HTTPException(status_code=404, detail=f'"{category}" notices are turned off')
