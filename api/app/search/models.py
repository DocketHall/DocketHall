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

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ..answers import PublicAnswer


class SearchHitOut(PublicAnswer):
    """``id``, ``href`` and ``slug`` are only on some kinds of hit. ``file_url`` opens the file in which the words are, at their page."""

    module_id: str
    module_label: str
    id: int | None = None
    title: str
    subtitle: str
    tab: str
    href: str | None = None
    slug: str | None = None
    file_url: str | None = None
    file_name: str | None = None


class SearchOut(PublicAnswer):
    query: str
    results: list[SearchHitOut]


class TransparencyMetricOut(PublicAnswer):
    label: str
    value: int
    tab: str


class TransparencyOut(PublicAnswer):
    metrics: list[TransparencyMetricOut]


class FoiaSummaryOut(PublicAnswer):
    total_requests: int
    fulfilled_count: int
    on_time_count: int
    compliance_rate_pct: float | None
    avg_fulfillment_days: float | None


class PerformanceSummaryOut(PublicAnswer):
    complaints_avg_resolution_days: float | None
    permits_avg_turnaround_days: float | None
    foia: FoiaSummaryOut


class ComplaintCategoryOut(PublicAnswer):
    category: str
    total_cases: int
    resolved_cases: int
    avg_resolution_days: float | None


class PermitTurnaroundOut(PublicAnswer):
    permit_type: str
    total_applications: int
    issued_count: int
    avg_turnaround_days: float | None


class FoiaDepartmentOut(PublicAnswer):
    department: str
    total_requests: int
    fulfilled_count: int
    on_time_count: int
    compliance_rate_pct: float | None
    avg_fulfillment_days: float | None


class PerformanceOut(PublicAnswer):
    generated_at: str
    summary: PerformanceSummaryOut
    complaints_by_category: list[ComplaintCategoryOut]
    permits_by_type: list[PermitTurnaroundOut]
    foia_by_department: list[FoiaDepartmentOut]
