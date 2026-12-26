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

"""The questions on a form, and whether the answers sent fit them."""
import json
from datetime import date
from typing import Any

from fastapi import HTTPException

from ....contact_answers import CONTACT_KINDS, check_contact_answer
from ....field_errors import field_error
from ....rows import Row

MAX_ANSWERS = 100
_MAX_ANSWERS_BYTES = 64 * 1024
_MAX_QUESTIONS_BYTES = 64 * 1024
_KINDS = {"text", "textarea", "number", "date", "select", "radio", "yes_no_explain", "impervious_table", *CONTACT_KINDS}
_CHOICES = ("select", "radio")
# Answers to every other kind are one value.
_SHAPES: dict[str, tuple[type, ...]] = {"yes_no_explain": (dict,), "impervious_table": (dict, list)}


def questions_on(form: Row) -> list[dict[str, Any]]:
    return list(form["fields"]) if isinstance(form["fields"], list) else []


# ------------------------------------------------------------------ what staff set up


def _as_key(text: str) -> str:
    return "".join(c if (c.isalnum() or c == "_") else "_" for c in text.lower()).strip("_")


def _texts(items: list) -> list[str]:
    return [str(item).strip()[:200] for item in items if str(item).strip()][:100]


def _clean_options(options: Any) -> list[str]:
    if isinstance(options, str):
        options = options.splitlines()
    return _texts(options) if isinstance(options, list) else []


def _clean_field(raw: dict[str, Any], number: int, label: str, taken: set[str]) -> dict[str, Any]:
    """One question, with a key that none before it has."""
    key = _as_key(str(raw.get("key") or "").strip())[:64] or _as_key(label)[:40] or f"field_{number}"
    if key in taken:
        key = f"{key}_{number}"
    kind = str(raw.get("type") or "text").strip()
    if kind not in _KINDS:
        kind = "text"
    item: dict[str, Any] = {
        "key": key,
        "section": str(raw.get("section") or "").strip()[:120],
        "label": label,
        "type": kind,
        "required": bool(raw.get("required", False)),
        "help_text": str(raw.get("help_text") or "").strip()[:1000],
    }
    if kind in _CHOICES:
        item["options"] = _clean_options(raw.get("options"))
    if kind == "impervious_table":
        rows = raw.get("rows")
        item["rows"] = _texts(rows) if isinstance(rows, list) else []
    if kind == "date" and _as_key(str(raw.get("not_before") or "")):
        item["not_before"] = _as_key(str(raw["not_before"]))[:64]
    return item


def _drop_broken_date_rules(fields: list[dict[str, Any]]) -> None:
    """A date can only be held to another date question that is still on the form."""
    dates = {f["key"] for f in fields if f["type"] == "date"}
    for field in fields:
        if "not_before" in field and field["not_before"] not in dates - {field["key"]}:
            del field["not_before"]


def clean_fields(fields: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The questions as they are stored. Those without a label are left out."""
    if not isinstance(fields, list):
        return []
    out: list[dict[str, Any]] = []
    taken: set[str] = set()
    for number, raw in enumerate(fields, start=1):
        label = str(raw.get("label") or "").strip()[:200] if isinstance(raw, dict) else ""
        if label:
            item = _clean_field(raw, number, label, taken)
            taken.add(item["key"])
            out.append(item)
    _drop_broken_date_rules(out)
    if len(json.dumps(out).encode("utf-8")) > _MAX_QUESTIONS_BYTES:
        raise HTTPException(status_code=413, detail="Form fields definition exceeds 64 KB limit")
    return out


def require_usable(questions: list[dict[str, Any]]) -> None:
    """Refuse to publish a form that the public could not fill in."""
    if not questions:
        raise HTTPException(
            status_code=400, detail="Add a question before publishing, or uncheck Published on Public Portal"
        )
    for question in questions:
        if question.get("type") in _CHOICES and not question.get("options"):
            raise HTTPException(
                status_code=400,
                detail=f"'{question['label']}' has no options to choose from. Add an option, or remove the question",
            )


# ------------------------------------------------------------------ what people answer


def refuse_oversized(sent: dict[str, Any]) -> None:
    if len(sent) > MAX_ANSWERS:
        raise HTTPException(status_code=400, detail="Too many response fields")
    if len(json.dumps(sent).encode("utf-8")) > _MAX_ANSWERS_BYTES:
        raise HTTPException(status_code=413, detail="Form submission payload exceeds 64 KB limit")


def _check_answer(question: dict[str, Any], key: str, answer: Any) -> None:
    kind = question.get("type") or ""
    shape = _SHAPES.get(kind)
    if answer is not None and (not isinstance(answer, shape) if shape else isinstance(answer, (dict, list))):
        raise field_error(f"Invalid value type for '{question.get('label', key)}'", ("responses", key))
    if kind in _CHOICES:
        options = question.get("options") or []
        chosen = str(answer or "").strip()
        if chosen and options and chosen not in options:
            raise field_error(f"Invalid option for '{question.get('label', key)}'", ("responses", key))
    try:
        check_contact_answer(kind, answer)
    except ValueError as exc:
        raise field_error(str(exc), ("responses", key)) from exc


def known_answers(questions: list[dict[str, Any]], sent: dict[str, Any]) -> dict[str, Any]:
    """The answers to questions on the form, checked. Anything else sent is dropped."""
    asked = {q["key"]: q for q in questions if isinstance(q, dict) and q.get("key")}
    answers = {}
    for key, answer in sent.items():
        if key in asked:
            _check_answer(asked[key], key, answer)
            answers[key] = answer
    return answers


def _day(question: dict[str, Any], answer: Any) -> date | None:
    typed = str(answer or "").strip()
    if not typed:
        return None
    try:
        return date.fromisoformat(typed)
    except ValueError as exc:
        raise field_error("Enter a valid date", ("responses", question["key"])) from exc


def require_date_order(questions: list[dict[str, Any]], answers: dict[str, Any]) -> None:
    """Refuse a date that is before the one the form holds it to. A blank date is not compared."""
    asked = {q["key"]: q for q in questions if isinstance(q, dict) and q.get("key")}
    for question in asked.values():
        first = asked.get(question.get("not_before") or "")
        if not first:
            continue
        earliest, day = _day(first, answers.get(first["key"])), _day(question, answers.get(question["key"]))
        if earliest and day and day < earliest:
            raise field_error(
                f"'{question.get('label', question['key'])}' cannot be before '{first.get('label', first['key'])}'",
                ("responses", question["key"]),
            )


def _is_explained(answer: Any) -> bool:
    if not isinstance(answer, dict):
        return False
    return str(answer.get("answer") or "").strip().lower() in ("yes", "no") and bool(str(answer.get("explanation") or "").strip())


def require_answers(questions: list[dict[str, Any]], answers: dict[str, Any]) -> None:
    """Refuse when a required question is not answered."""
    for question in questions:
        if not question.get("required"):
            continue
        answer = answers.get(question["key"])
        if question.get("type") == "yes_no_explain":
            if not _is_explained(answer):
                raise field_error(f"'{question['label']}' requires Yes/No and explanation", ("responses", question["key"]))
        elif not str(answer or "").strip():
            raise field_error(f"'{question['label']}' is required", ("responses", question["key"]))


def answer_text(val: Any) -> str:
    """An answer as one line, for emails and spreadsheets."""
    if isinstance(val, dict):
        if "answer" in val or "explanation" in val:
            return f"{val.get('answer', '')}: {val.get('explanation', '')}".strip(": ")
        return json.dumps(val)
    if isinstance(val, list):
        return json.dumps(val)
    return str(val if val is not None else "")
