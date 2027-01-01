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

"""What the endpoints in this folder answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ..answers import LEFT_OUT, Answer
from .values import (CheckStatus, ReportSummary)


class PdfCheckOut(Answer):
    id: str
    label: str
    status: CheckStatus
    detail: str


class PdfReportOut(Answer):
    filename: str
    page_count: int
    is_tagged: bool
    compliant: bool
    summary: ReportSummary
    detail: str
    needs_human_review: bool
    score: int
    checks: list[PdfCheckOut]
    strict_compliant: bool
    strict_blockers: list[str]
    barely_typed_pages: list[int] = LEFT_OUT


class PdfUploadCheckOut(PdfReportOut):
    problems: list[str]


class FileProblemsOut(Answer):
    """What a screen reader would have trouble with in a stored file."""

    problems: list[str]


class PdfIssueOut(Answer):
    rule: str
    description: str
    failed_checks: int = LEFT_OUT


class PdfUaValidationOut(Answer):
    available: bool
    # None when the file was not checked: `message` says why.
    compliant: bool | None
    profile: str
    failed_rules: int
    failed_checks: int
    issues: list[PdfIssueOut]
    message: str = LEFT_OUT
