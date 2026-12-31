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

"""The results of DocketHall's own accessibility tests, which a city can show in its accessibility statement.

They ship with each release, so a city shows those of the version it runs. The file is written by
``e2e/a11y/tools/generate_a11y_evidence.py --publish``; never change it by hand. The PDFs that DocketHall makes have their
own file, written by the same script with ``--pdf-samples``.
"""
from collections import Counter
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from ....values.dates import long_date
from ....values.civic_time import city_timezone
from ....db.rows import Conn

RESULTS_FILE = Path(__file__).with_name("accessibility_results.json")
PDF_RESULTS_FILE = Path(__file__).with_name("pdf_accessibility_results.json")
RESULTS_PLACEHOLDER = "{{accessibility_results}}"


@lru_cache(maxsize=1)
def saved_results() -> dict[str, Any]:
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def saved_pdf_results() -> dict[str, Any]:
    return json.loads(PDF_RESULTS_FILE.read_text(encoding="utf-8"))


def _tested_on(conn: Conn, saved: dict[str, Any]) -> str:
    day = datetime.fromisoformat(saved["tested_at"]).astimezone(city_timezone(conn))
    return long_date(day)


def _counts(rows: list[dict[str, Any]]) -> str:
    count = Counter(r["result"] for r in rows)
    parts = [f"**{count['Passed']} passed**", f"{count['Did not pass']} did not pass", f"{count['Does not apply']} do not apply"]
    if count["Not tested"]:
        parts.append(f"{count['Not tested']} have not been fully tested")
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def _pdf_row(row: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    """One result across every kind of PDF, and in the note which kinds differ. "Passed" means every kind passed."""
    found = set(row["results"].values())
    result = next((name for name in ("Did not pass", "Not tested", "Passed") if name in found), "Does not apply")
    note = row["note"]
    if len(found) > 1:
        note = " ".join(
            f"{name}: {', '.join(names[kind] for kind, value in row['results'].items() if value == name)}."
            for name in sorted(found)
        )
    return {**{key: row[key] for key in ("id", "title", "level", "new_in_2_2")}, "result": result, "note": note}


def _pdf_rows() -> list[dict[str, Any]]:
    saved = saved_pdf_results()
    names = {kind["id"]: kind["name"] for kind in saved["kinds"]}
    return [_pdf_row(row, names) for row in saved["criteria"]]


def _pdf_judged(saved: dict[str, Any]) -> str:
    """Who and what judged the PDFs, and what was left out. No person tested them, and the statement says so."""
    if not saved.get("judge"):
        return "- No person has checked these PDFs. These results come from the script alone, with no screen reader or AI model."
    said = [
        f"- No person has checked these PDFs. Scripts checked them, and an AI model, {saved['judge']}, judged their "
        "pages and tags" + (", and a written record of what the VoiceOver screen reader said. That record may be from "
                            "an earlier version of the software. No person listened." if saved.get("voiceover") else
                            ". No screen reader was used.") + " No person has checked the model's answers.",
    ]
    if saved.get("voiceover"):
        said.append(
            "- What a screen reader says also depends on the program that shows the file. In our recordings, a "
            "version of Chrome made for testing often did not say table headers with table cells, and got headings and "
            "lists wrong. Safari skipped two list items in one file. A file could still pass when its tags were right and the viewer was at fault."
        )
    said.append(
        "- On a Mac, to follow links in a PDF by keyboard, try Google Chrome or Firefox: press Tab to reach a link. In "
        "our scripted tests, the keyboard reached no links in Preview or Safari; the scrolling keys still worked. A "
        "person who tried one file with Full Keyboard Access turned on reached no links in either. Our scripts tried "
        "Firefox and Chromium's PDF viewer, which Google Chrome is built on, in a Linux container, not Google Chrome "
        "itself or Firefox on a Mac. The person tried that file in Google Chrome on a Mac too, where Tab reached a link."
    )
    said.append(
        "- Reflow was tested on a page made from each file's tags, not in any PDF viewer. No real phone was "
        "turned to test orientation."
    )
    older = [row for row in saved["criteria"] if not row["new_in_2_2"]]
    none = [row["id"] for row in older if set(row["results"].values()) == {"Not tested"}]
    part = [row["id"] for row in older if "Not tested" in row["results"].values() and row["id"] not in none]
    gaps = [f"Not tested for any kind of PDF: {', '.join(none)}."] if none else []
    gaps += [f"Not tested for some kinds: {', '.join(part)}."] if part else []
    # Said even when every criterion passed
    said.append(" ".join(("-", *gaps, "Windows screen readers and Adobe Acrobat were not tested.")))
    return "\n".join(said)


def _pdf_summary(conn: Conn) -> str:
    saved = saved_pdf_results()
    older = [r for r in _pdf_rows() if not r["new_in_2_2"]]
    return "\n\n".join((
        "**The PDF files this software makes**, such as agenda packets, bill receipts and permit summaries, were "
        f"tested separately, with results put together on {_tested_on(conn, saved)}: {len(saved['kinds'])} kinds of PDF, "
        f"filled with made-up sample data. WCAG 2.1 has {len(older)} Level A and AA criteria: {_counts(older)}.",
        f"{_pdf_judged(saved)}\n"
        "- The results do not cover files that the city or anyone else uploads, or what is in them. We tested how "
        "the software turns an attached file into a PDF, but only with made-up sample files.\n"
        "- These PDFs support English only. Text in another language is not marked as such, and a screen reader "
        "may say it wrong.",
    ))


def summary(conn: Conn) -> str:
    """What was tested, how many criteria passed, and what the tests do not show. Every number comes from the saved results."""
    saved = saved_results()
    rows = saved["criteria"]
    older = [r for r in rows if not r["new_in_2_2"]]
    heard = f"the VoiceOver screen reader ({saved['voiceover']})" if saved["voiceover"] else ""
    return "\n\n".join((
        f"This site runs on DocketHall. Its makers tested the software on {_tested_on(conn, saved)}, "
        "on sample data, against the Level A and AA criteria of WCAG:",
        f"- **WCAG 2.1**, which the federal ADA rule requires, has {len(older) + 1} criteria. One of them, 4.1.1 "
        "Parsing, is not counted here, because its authors now treat it as always met by web pages. Of the other "
        f"{len(older)}: {_counts(older)}.\n"
        f"- **WCAG 2.2**, the newer version, has {len(rows)} criteria: {_counts(rows)}.",
        "These tests have limits:",
        "- They are DocketHall's own automated tests, not an independent audit.\n"
        "- They do not cover what the city adds, such as documents, photos, page text and colors, or outside services such as payments, maps and video.\n"
        + (f"- The tests used {heard} on only some tasks and controls. Screen readers for Windows were not tested.\n" if heard else "- They did not use a screen reader.\n")
        + "- Physical phones were not tested.\n"
        + f"- An AI model, {saved['judge']}, judged the words and pictures that need a reader. No person has checked its answers.",
        _pdf_summary(conn),
    ))


def public_results(conn: Conn) -> dict[str, Any]:
    pdf = saved_pdf_results()
    return {
        "tested_on": _tested_on(conn, saved_results()), "criteria": saved_results()["criteria"],
        "pdf": {"tested_on": _tested_on(conn, pdf), "kinds": [kind["name"] for kind in pdf["kinds"]], "criteria": _pdf_rows()},
    }
