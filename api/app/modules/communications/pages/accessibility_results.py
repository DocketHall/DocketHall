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
``scripts/generate_a11y_evidence.py --publish``; never change it by hand.
"""
from collections import Counter
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from ....civic_time import city_timezone
from ....rows import Conn

RESULTS_FILE = Path(__file__).with_name("accessibility_results.json")
RESULTS_PLACEHOLDER = "{{accessibility_results}}"


@lru_cache(maxsize=1)
def saved_results() -> dict[str, Any]:
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8"))


def _tested_on(conn: Conn) -> str:
    day = datetime.fromisoformat(saved_results()["tested_at"]).astimezone(city_timezone(conn))
    return f"{day:%B} {day.day}, {day.year}"


def _counts(rows: list[dict[str, Any]]) -> str:
    count = Counter(r["result"] for r in rows)
    parts = [f"**{count['Passed']} passed**", f"{count['Did not pass']} did not pass", f"{count['Does not apply']} do not apply"]
    if count["Not tested"]:
        parts.append(f"{count['Not tested']} have not been fully tested")
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def summary(conn: Conn) -> str:
    """What was tested, how many criteria passed, and what the tests do not show. Every number comes from the saved results."""
    saved = saved_results()
    rows = saved["criteria"]
    older = [r for r in rows if not r["new_in_2_2"]]
    heard = f"the VoiceOver screen reader ({saved['voiceover']})" if saved["voiceover"] else ""
    return "\n\n".join((
        f"This site runs on DocketHall. Its makers tested the software on {_tested_on(conn)}, "
        "on sample data, against the Level A and AA criteria of WCAG:",
        f"- **WCAG 2.1**, which the federal ADA rule requires, has {len(older)} criteria: {_counts(older)}.\n"
        f"- **WCAG 2.2**, the newer version, has {len(rows)} criteria: {_counts(rows)}.",
        "These tests have limits:",
        "- They are DocketHall's own automated tests, not an independent audit.\n"
        "- They do not cover what the city adds, such as documents, photos, page text and colors, or outside services such as payments, maps and video.\n"
        + (f"- They used {heard}. Screen readers for Windows were not tested.\n" if heard else "- They did not use a screen reader.\n")
        + f"- An AI model, {saved['judge']}, judged the words and pictures that need a reader. No person has checked its answers.",
    ))


def public_results(conn: Conn) -> dict[str, Any]:
    return {"tested_on": _tested_on(conn), "criteria": saved_results()["criteria"]}
