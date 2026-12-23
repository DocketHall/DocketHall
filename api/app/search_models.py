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

"""What the public search and transparency endpoints answer, for the generated API description.

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from .answers import Answer


class SearchHitOut(Answer):
    """``id``, ``href`` and ``slug`` are only on some kinds of hit."""

    module_id: str
    module_label: str
    id: int | None = None
    title: str | None
    subtitle: str | None
    tab: str
    href: str | None = None
    slug: str | None = None


class SearchOut(Answer):
    query: str
    results: list[SearchHitOut]


class TransparencyMetricOut(Answer):
    label: str
    value: int
    tab: str


class TransparencyOut(Answer):
    metrics: list[TransparencyMetricOut]


class FoiaSummaryOut(Answer):
    total_requests: int
    fulfilled_count: int
    on_time_count: int
    compliance_rate_pct: float | None
    avg_fulfillment_days: float | None


class PerformanceSummaryOut(Answer):
    complaints_avg_resolution_days: float | None
    permits_avg_turnaround_days: float | None
    foia: FoiaSummaryOut


class ComplaintCategoryOut(Answer):
    category: str
    total_cases: int
    resolved_cases: int
    avg_resolution_days: float | None


class PermitTypeOut(Answer):
    permit_type: str
    total_applications: int
    issued_count: int
    avg_turnaround_days: float | None


class FoiaDepartmentOut(Answer):
    department: str
    total_requests: int
    fulfilled_count: int
    on_time_count: int
    compliance_rate_pct: float | None
    avg_fulfillment_days: float | None


class PerformanceOut(Answer):
    generated_at: str
    summary: PerformanceSummaryOut
    complaints_by_category: list[ComplaintCategoryOut]
    permits_by_type: list[PermitTypeOut]
    foia_by_department: list[FoiaDepartmentOut]
