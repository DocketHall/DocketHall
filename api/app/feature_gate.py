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

A feature with routes of its own is listed here once. Data that shares a route
with something else (notice categories, directory resources, search results) is
filtered where it is read.
"""
from __future__ import annotations

import re

from fastapi import HTTPException, Request

from .registry import is_feature_enabled

# (module, feature, path pattern)
FEATURE_ROUTES: tuple[tuple[str, str, re.Pattern[str]], ...] = tuple(
    (module, feature, re.compile(pattern))
    for module, feature, pattern in (
        ("agendas", "backlog", r"^/api/agendas/backlog(/|$)"),
        ("agendas", "backlog", r"^/api/agendas/[^/]+/items/[^/]+/move-to-backlog$"),
        ("agendas", "council_submissions", r"^/api/agendas/council/"),
        ("reservations", "reservations", r"^/api/calendar/(reservations|facilities)(/|$)"),
        ("reservations", "spot_reservations", r"^/api/calendar/spots(/|$)"),
        ("reservations", "programs", r"^/api/calendar/programs(/|$)"),
        ("citations", "online_contest", r"^/api/payments/public/bills/contest$"),
        ("communications", "blog", r"^/api/blog(/|$)"),
        ("communications", "resources", r"^/api/directory/resources(/|$)"),
        ("complaints", "work_orders", r"^/api/complaints/work-orders(/|$)"),
        ("complaints", "nov_enforcement", r"^/api/complaints/[^/]+/nov(-pdf)?$"),
        ("licensing", "contractors", r"^/api/permits/contractors(/|$)"),
        ("licensing", "compliance_programs", r"^/api/permits/compliance-programs(/|$)"),
        ("permits", "property_360", r"^/api/permits/parcels/profile$"),
        ("permits", "reports", r"^/api/permits/reports(/|$)"),
        ("records", "foia_requests", r"^/api/records/requests(/|$)"),
        ("utilities", "late_fees", r"^/api/utilities/apply-late-fees$"),
        ("utilities", "csv_import", r"^/api/utilities/(import-csv|csv-template)$"),
    )
)

# Notice categories that have their own switch.
_NOTICE_CATEGORY_FEATURES = {"bid": "bids", "job": "jobs"}


def enforce_feature_switches(request: Request) -> None:
    path = request.url.path
    for module, feature, pattern in FEATURE_ROUTES:
        if pattern.search(path) and not is_feature_enabled(module, feature):
            raise HTTPException(status_code=404, detail=f'Feature "{feature}" in "{module}" is disabled')


def off_notice_categories() -> list[str]:
    return [c for c, f in _NOTICE_CATEGORY_FEATURES.items() if not is_feature_enabled("communications", f)]


def require_notice_category(category: str) -> None:
    if category in off_notice_categories():
        raise HTTPException(status_code=404, detail=f'"{category}" notices are turned off')
