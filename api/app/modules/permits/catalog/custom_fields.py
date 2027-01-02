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

"""A permit type's own fields and steps: tidying what staff set up, and checking what an applicant answered."""

from collections.abc import Collection
from itertools import count
from typing import Any, get_args

from ....answers.contact_answers import check_contact_answer
from ....db.rows import Row
from ....values.field_errors import field_error
from ..values import CustomFieldType


REQUIRED_FIELD_LABELS = {
    "applicant_email": "Email Address",
    "applicant_phone": "Phone Number",
    "property_address": "Location / Land Address",
    "building_name": "Building / Beach / Zone",
    "suite_name": "Suite / Rack / Slot #",
    "parcel_id": "Parcel Number",
    "owner_name": "Owner Name",
    "contractor_name": "Contractor Name",
    "contractor_license": "Contractor License #",
    "estimated_value": "Estimated Value",
    "project_description": "Description / Vessel Details",
}


def clean_workflow_template(steps: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    if steps is None:
        return None
    out: list[dict[str, Any]] = []
    for raw in steps:
        if not isinstance(raw, dict):
            continue
        step_name = str(raw.get("step_name") or "").strip()[:120]
        if not step_name:
            continue
        out.append({
            "step_name": step_name,
            "department": str(raw.get("department") or "").strip()[:80],
            "assigned_to": str(raw.get("assigned_to") or "").strip()[:120],
        })
    return out


_VALID_CUSTOM_FIELD_TYPES = get_args(CustomFieldType)


def questions_of(kind: Row | dict | None, item: Row | dict | None) -> list[dict[str, Any]]:
    """What an application is asked beyond the standard fields: the questions of its category, then those of its item.

    Either may be gone from the catalog.
    """
    return [question for asked in (kind, item) if asked for question in asked["custom_fields"] or []]


def keys_of(questions: list[dict[str, Any]]) -> set[str]:
    return {question["key"] for question in questions}


def clean_custom_fields(fields: list[dict[str, Any]] | None, taken: Collection[str] = ()) -> list[dict[str, Any]] | None:
    """The questions as they are stored, each with a key of its own.

    `taken` has the keys of the questions asked on the same application: of the category for an item, of every item for a category.
    """
    if fields is None:
        return None
    out: list[dict[str, Any]] = []
    seen: set[str] = set(taken)
    for idx, raw in enumerate(fields):
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label") or "").strip()
        if not label:
            continue
        raw_key = str(raw.get("key") or "").strip().lower()
        key = "".join(c if (c.isalnum() or c == "_") else "_" for c in raw_key).strip("_")
        if not key:
            key = "".join(c if (c.isalnum() or c == "_") else "_" for c in label.lower()).strip("_")[:40] or f"field_{idx + 1}"
        if key in seen:
            key = next(other for number in count(idx + 1) if (other := f"{key}_{number}") not in seen)
        seen.add(key)
        ftype = str(raw.get("type") or "text").strip()
        if ftype not in _VALID_CUSTOM_FIELD_TYPES:
            ftype = "text"
        item: dict[str, Any] = {
            "key": key,
            "section": str(raw.get("section") or "").strip(),
            "label": label,
            "type": ftype,
            "required": bool(raw.get("required", False)),
            "help_text": str(raw.get("help_text") or "").strip(),
        }
        if ftype == "impervious_table":
            raw_rows = raw.get("rows")
            rows = [str(r).strip() for r in raw_rows if str(r).strip()] if isinstance(raw_rows, list) else []
            item["rows"] = rows or [
                "Home Footprint",
                "Garage",
                "Deck / Porch / Patio",
                "Driveway / Parking",
                "Total Impervious Surface (sq ft)",
            ]
        out.append(item)
    return out


def clean_custom_data(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if str(k).strip()}


def _has_table_entry(value: Any) -> bool:
    return isinstance(value, dict) and any(
        isinstance(row_vals, dict) and any(str(row_vals.get(col) or "").strip() for col in ("existing", "proposed", "change"))
        for row_vals in value.values()
    )


def _missing_answer(field: dict[str, Any], val: Any, type_name: str) -> str | None:
    """What to say when a required field was not answered, or None when it was."""
    label = field.get("label") or field["key"]
    ftype = field.get("type") or "text"
    if ftype == "yes_no_explain":
        ans = str(val.get("answer") or "").strip().lower() if isinstance(val, dict) else ""
        exp = str(val.get("explanation") or "").strip() if isinstance(val, dict) else ""
        if ans not in ("yes", "no") or not exp:
            return f"'{label}' requires a Yes/No selection and explanation for {type_name}"
    elif ftype == "impervious_table":
        if not _has_table_entry(val):
            return f"'{label}' requires at least one entry for {type_name}"
    elif not str(val or "").strip():
        return f"'{label}' is required for {type_name}"
    return None


def validate_custom_data(custom_fields: list[dict[str, Any]], custom_data: dict[str, Any], type_name: str) -> None:
    for f in custom_fields:
        try:
            check_contact_answer(f.get("type") or "text", custom_data.get(f["key"]))
        except ValueError as exc:
            raise field_error(str(exc), ("custom_data", f["key"])) from exc
        if not f.get("required"):
            continue
        key = f["key"]
        problem = _missing_answer(f, custom_data.get(key), type_name)
        if problem:
            raise field_error(problem, ("custom_data", key))


def clean_required_fields(fields: list[str] | None) -> list[str] | None:
    if fields is None:
        return None
    out: list[str] = []
    seen: set[str] = set()
    for f in fields:
        k = str(f or "").strip()
        if k in REQUIRED_FIELD_LABELS and k not in seen:
            out.append(k)
            seen.add(k)
    return out


def each_once(names: list[str]) -> list[str]:
    """The lines of a list that staff typed, such as the agencies to choose from: each once, whatever the capitals."""
    kept: dict[str, str] = {}
    for name in filter(None, map(str.strip, names)):
        kept.setdefault(name.lower(), name)
    return list(kept.values())
