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

"""What an accessibility report is made of, shared by the PDF and Office checks.

Like every file that check_worker.py loads, this must not import the application.
"""
import re
from typing import Any

NEEDS_REVIEW = "Needs human review"
_NEEDS_REVIEW_DETAIL = "No problems found by automatic checks, needs human review."
# Warnings that the strict publishing policy treats as failures
_STRICT_WARNINGS = frozenset({"alt_text", "title_match", "tag_content", "headings"})
_PLACEHOLDER_ALT = frozenset({"alternative text", "alt text", "alt", "image", "picture", "photo", "graphic", "figure", "logo"})
# What the app itself writes for a picture that came with no description
STAND_IN_ALT_RE = re.compile(r"(?is)\s*(image; the original file gives no description|.*\(no description provided\))\s*")
_PLACEHOLDER_TITLE_RE = re.compile(
    r"^(untitled.*|document\s*\d*|binder\s*\d*|presentation\s*\d*|book\s*\d*|scan(ned)?[\s_-]*\d*|request|"
    r"microsoft (word|excel|powerpoint) - .*|.*\btemplate\b.*|.*\.(pdf|docx?|xlsx?|pptx?|indd|pub))$",
    re.IGNORECASE,
)


def is_placeholder_title(title: str) -> bool:
    return bool(_PLACEHOLDER_TITLE_RE.match((title or "").strip()))


def is_placeholder_alt(alt: str) -> bool:
    text = (alt or "").strip().lower()
    return (
        bool(STAND_IN_ALT_RE.fullmatch(text))
        or not text.strip(".\u2026 ")
        or text in _PLACEHOLDER_ALT
        or bool(re.fullmatch(r"[\w -]+\.(png|jpe?g|gif|webp|tiff?|bmp|svg)", text))
    )


def format_page_list(pages: list[int]) -> str:
    """1-based page numbers, compactly: [2, 5, 6, 7] -> '2, 5-7'."""
    ranges: list[list[int]] = []
    for num in sorted(set(pages)):
        if ranges and num == ranges[-1][1] + 1:
            ranges[-1][1] = num
        else:
            ranges.append([num, num])
    return ", ".join(str(lo) if lo == hi else f"{lo}-{hi}" for lo, hi in ranges)


def named_pages(pages: list[int], one: str = "", many: str = "", *, word: str = "page") -> str:
    """These pages in a sentence: "page 3", "pages 2, 5-7". With ("is", "are"), the verb that fits follows."""
    single = len(set(pages)) == 1
    return f"{word}{'' if single else 's'} {format_page_list(pages)} {one if single else many}".rstrip()


def pages_said(detail: str) -> str:
    """The pages that named_pages() put in a sentence: "page 3", "pages 2, 5-7", or "" when it names none."""
    found = re.search(r"\bpages? \d+(?:-\d+)?(?:, \d+(?:-\d+)?)*", detail, re.IGNORECASE)
    return found.group().lower() if found else ""


def check_result(check_id: str, label: str, status: str, detail: str) -> dict[str, str]:
    return {"id": check_id, "label": label, "status": status, "detail": detail}


def with_strict_result(report: dict[str, Any]) -> dict[str, Any]:
    """Add what the strict publishing policy decides: these warnings mean a person cannot use part of the file."""
    blockers = [
        c["id"] for c in report["checks"]
        if c["status"] == "fail" or (c["status"] == "warn" and c["id"] in _STRICT_WARNINGS)
    ]
    return {**report, "strict_compliant": bool(report["compliant"]) and not blockers, "strict_blockers": blockers}


def score_report(filename: str, page_count: int, is_tagged: bool, checks: list[dict[str, str]]) -> dict[str, Any]:
    total = len(checks)
    points = sum(1.0 if c["status"] == "pass" else (0.5 if c["status"] == "warn" else 0.0) for c in checks)
    score = int(round((points / total) * 100)) if total else 0
    fail_count = sum(1 for c in checks if c["status"] == "fail")
    warn_count = sum(1 for c in checks if c["status"] == "warn")
    summary = NEEDS_REVIEW if fail_count == 0 and warn_count == 0 else ("Needs Attention" if fail_count == 0 else "Non-Compliant")

    return with_strict_result({
        "filename": filename or "document.pdf",
        "page_count": page_count,
        "is_tagged": is_tagged,
        "compliant": fail_count == 0 and is_tagged,
        "summary": summary,
        "detail": _NEEDS_REVIEW_DETAIL if summary == NEEDS_REVIEW else "Automatic checks found problems.",
        "needs_human_review": True,
        "score": score,
        "checks": checks,
    })
