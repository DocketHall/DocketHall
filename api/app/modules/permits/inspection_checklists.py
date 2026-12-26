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

"""The items an inspector ticks off, by type of inspection."""

from typing import Any


_INSPECTION_CHECKLIST_TEMPLATES: dict[str, list[str]] = {
    "footing": [
        "Property lines / setbacks verified against site plan",
        "Excavation depth below frost line & undisturbed soil",
        "Formwork, rebar size/spacing, and anchor bolts verified",
    ],
    "framing": [
        "Load-bearing headers, beams, and joist spans match approved plans",
        "Fireblocking, draftstopping, and hurricane ties installed",
        "Egress window dimensions & sill heights compliant",
    ],
    "electrical": [
        "Service panel grounding, bonding, and GFCI/AFCI protection",
        "Box fill, wire gauge, and nail-plate protection verified",
        "Smoke / CO interconnected detectors installed",
    ],
    "plumbing": [
        "DWV water/air pressure test holding without leaks",
        "Proper pipe slope, venting, and cleanout access",
        "Backflow preventer & water heater T&P relief installed",
    ],
    "erosion": [
        "Silt fence / perimeter sediment controls properly trenched",
        "Construction entrance stabilized & street free of sediment",
        "Stormwater/wetland buffer stakes intact",
    ],
    "final": [
        "All prior rough/trade inspections passed",
        "Address numbers visible from street",
        "Handrails, guardrails, and safety glazing compliant",
        "Site grading & erosion stabilization complete",
    ],
}


def inspects_permitted_work(inspection_type: str) -> bool:
    """Whether the visit checks work that needs an issued permit, rather than the site or something of the city's own."""
    low = inspection_type.lower()
    return any(key in low for key in _INSPECTION_CHECKLIST_TEMPLATES)


def default_checklist_for(inspection_type: str) -> list[dict[str, str]]:
    low = inspection_type.strip().lower()
    for key, items in _INSPECTION_CHECKLIST_TEMPLATES.items():
        if key in low:
            return [{"item": txt, "status": "pending", "note": ""} for txt in items]
    return [
        {"item": "Work matches approved permit plans & conditions", "status": "pending", "note": ""},
        {"item": "Safety & Municipal Code requirements verified", "status": "pending", "note": ""},
    ]


def clean_checklist(raw: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        item = str(entry.get("item") or "").strip()
        if not item:
            continue
        st = str(entry.get("status") or "pending").strip().lower()
        if st not in ("pending", "pass", "fail", "na"):
            st = "pending"
        out.append({"item": item, "status": st, "note": str(entry.get("note") or "").strip()})
    return out
