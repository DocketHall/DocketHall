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

"""Checks of a permit against the City Code, written by the assistant when staff ask for one.

The assistant is passed in by ``ai_review_routes.py``: this file does not import it.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException

from ....audit import record_audit
from ....db import pool
from ....db.rows import Row
from . import ai_review_queries as queries

# Given what to ask, who asks and the tools it may use: the report, or "" for none, and the model that wrote it.
type WriteReport = Callable[[str, dict, set[str]], tuple[str, str]]

_TOOLS = {"get_permit_details", "search_city_code", "get_city_code_section"}
_FOR_STAFF = (
    " Write the report for city staff, who read it on the permit. Say where a fact comes from in their words, such as "
    "the application, the fee ledger or a City Code section. Never name the tools or functions you used."
)
# What to call each tool where the model names it all the same.
_IN_WORDS = {
    "get_permit_details": "the permit record",
    "search_city_code": "the City Code search",
    "get_city_code_section": "the City Code",
    "read_permit_document": "the attached documents",
}
_TOOL_NAME = re.compile(
    rf"(?:\b(the)\s+)?[`'\"*]*\b({'|'.join(_IN_WORDS)})\b(?:\([^()]*\))?[`'\"*]*(?:\s+(?:tool|function)s?\b)?", re.IGNORECASE
)
_READ_DOCUMENTS = " If the permit has attached documents, call read_permit_document to inspect their extracted text."


@dataclass(frozen=True)
class Check:
    name: str
    feature: str  # its switch, in the assistant's module
    question: str


CHECKS = {
    "completeness": Check(
        "Completeness Check",
        "permit_completeness_check",
        "Evaluate permit {number} for application completeness against the Municipal City Code: "
        "use get_permit_details and search_city_code to list every required item, document, fee, and form field, "
        "what is currently provided, and what is missing.",
    ),
    "code_check": Check(
        "City Code Check",
        "permit_code_check",
        "Evaluate permit {number} substantively against the Municipal City Code "
        "(regardless of whether the application is complete or incomplete): use get_permit_details and "
        "search_city_code to check zoning, setbacks, lot/impervious coverage, use rules, and approval standards, "
        "and identify any compliance issues, required variances, or conditions.",
    ),
}


def without_tool_names(report: str) -> str:
    """The report with the assistant's inner names replaced by what they stand for."""
    def in_words(found: re.Match[str]) -> str:
        words = _IN_WORDS[found[2].lower()]
        return words[0].upper() + words[1:] if found[1] == "The" else words

    return _TOOL_NAME.sub(in_words, report)


def _is_current(review: Row, last_modified: datetime | None) -> bool:
    return bool(last_modified and review["created_at"] and review["created_at"] >= last_modified)


def _shown(review: Row) -> dict:
    created_at = review["created_at"]
    return {
        "id": review["id"],
        "check_type": review["check_type"],
        "model": review["model"],
        "report": review["report"],
        "created_by": review["created_by"],
        "created_at": created_at.isoformat() if created_at else "",
    }


def list_reviews(permit_id: int) -> dict:
    """The latest reports, and for each check whether one was made since the permit last changed."""
    with pool.connection() as conn:
        last_modified = queries.last_modified(conn, permit_id)
        rows = queries.recent_reviews(conn, permit_id)
    reviews = [{**_shown(row), "is_current": _is_current(row, last_modified)} for row in rows]
    current = {review["check_type"] for review in reviews if review["is_current"]}
    return {"reviews": reviews, "up_to_date": {check: check in current for check in CHECKS}}


def evaluate(permit_id: int, check_type: str, user: dict, write_report: WriteReport, *, read_documents: bool) -> dict:
    """Have a report written and keep it, or return the last one if the permit has not changed since."""
    with pool.connection() as conn:
        number = queries.permit_number(conn, permit_id)
        if number is None:
            raise HTTPException(status_code=404, detail="Permit not found")
        latest = queries.latest_review(conn, permit_id, check_type)
        if latest and _is_current(latest, queries.last_modified(conn, permit_id)):
            return {
                "cached": True,
                "message": "Permit has not changed since the last check.",
                "review": {**_shown(latest), "is_current": True},
            }
    # Only the number goes in the prompt. What the applicant wrote reaches the model through
    # get_permit_details, which marks it as untrusted.
    question = CHECKS[check_type].question.format(number=number) + _FOR_STAFF
    tools = set(_TOOLS)
    if read_documents:
        question += _READ_DOCUMENTS
        tools.add("read_permit_document")
    report, model = write_report(question, user, tools)
    report = without_tool_names(report)
    if not report:
        raise HTTPException(status_code=502, detail="AI returned an empty evaluation. Please try again.")
    with pool.connection() as conn:
        review = queries.add_review(conn, permit_id, check_type, model, report, user["username"])
        record_audit(user["username"], "ai.permit_evaluate", "permits", number, f"{number} ({check_type})", conn=conn)
    return {"review": _shown(review)}
