"""PDF_WCAG_RESULTS.md: a line for each criterion, with how it was tested and how many planted faults were caught.

e2e/a11y/tools/pdf_a11y_results.py writes it. It looks like the web pages' WCAG_RESULTS.md, and says more than the statement.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

ORDER = ("Passed", "Partly tested", "Did not pass", "Does not apply", "Not tested")
# The ways pdf_criteria.json lists under "needs". Another way is shown by its own name.
WAYS = {
    "script": "by script", "judge": "by reading it (AI judge)", "voiceover": "with VoiceOver", "keyboard": "by keyboard",
    "orientation": "by script, turning the page in a browser", "reflow": "by script, on a narrow page built from the tags",
    "reflow_judge": "by reading that page (AI judge)",
}


def overall(row: dict[str, Any]) -> str:
    found = set(row["results"].values())
    if "Did not pass" in found:
        return "Did not pass"
    if found == {"Passed", "Not tested"}:
        return "Partly tested"
    return next((name for name in ("Not tested", "Passed") if name in found), "Does not apply")


def planted(criterion: dict[str, Any], rounds: dict[str, Any]) -> str:
    """Faults planted and caught: one for each script check, and those each AI judge was given."""
    given = len(criterion.get("checks", []))  # no report is written if a check misses its fault
    missed = 0
    for way in rounds.values():
        for exam in way.get("exam", []):
            if exam["criterion"] == criterion["id"]:
                given += exam["faulty"]
                missed += len(exam["missed"])
    return f"{given - missed} of {given}" if given and "doesNotApply" not in criterion else ""


def _counts(rows: list[dict[str, Any]]) -> str:
    found = Counter(overall(row) for row in rows)
    return f"{len(rows)} criteria. " + ", ".join(f"{name}: {found[name]}" for name in ORDER) + "."


def _line(row: dict[str, Any], criterion: dict[str, Any], names: dict[str, str], rounds: dict[str, Any]) -> str:
    result, note = overall(row), row["note"]
    ways = ", ".join(WAYS.get(way, way) for way in criterion.get("needs", []) if way != "person")
    caught = planted(criterion, rounds)
    if result == "Not tested":
        ways = caught = ""
    elif result == "Passed":
        note = ""
    elif result != "Does not apply":
        for kind in ("Did not pass", "Not tested"):
            which = [names[k] for k, value in row["results"].items() if value == kind]
            note += f" {kind}: {', '.join(which)}." if which else ""
    new = " (new in 2.2)" if row["new_in_2_2"] else ""
    note = note.strip().replace("|", "\\|")
    return f"| {row['id']} {row['title']}{new} | {row['level']} | {result} | {ways} | {caught} | {note} |"


def build(saved: dict[str, Any], criteria: list[dict[str, Any]], rounds: dict[str, Any], samples: int, statement: str) -> str:
    rules = {criterion["id"]: criterion for criterion in criteria}
    names = {kind["id"]: kind["name"] for kind in saved["kinds"]}
    rows = saved["criteria"]
    heard = f"used {saved['voiceover'].removeprefix('VoiceOver ')}." if saved["voiceover"] else "not used."
    judge = f"{saved['judge']} judged the pages, the tags and a written record of what VoiceOver said." if saved["judge"] else "not used."
    viewers = statement.partition("**How well a file is read also depends on the viewer.**")[2].partition("<!--")[0].strip()
    lines = [
        "# WCAG 2.2 Level A and AA: test results for the PDFs that DocketHall makes",
        "",
        f"**Commit:** `{saved['version']}`  ",
        f"**Put together:** `{saved['tested_at']}`  ",
        # 4.1.1 is in WCAG 2.1 only
        f"**WCAG 2.2:** {_counts([row for row in rows if row['id'] != '4.1.1'])}  ",
        f"**WCAG 2.1:** {_counts([row for row in rows if not row['new_in_2_2']])}  ",
        f"**VoiceOver:** {heard} Windows screen readers, such as NVDA and JAWS, were not tested.  ",
        f"**AI judge:** {judge} No person has checked the PDFs or its answers.",
        "",
        f"These are DocketHall's own tests, on {samples} made-up samples of {len(names)} kinds of PDF. They are not an independent audit. "
        "They do not cover files that a city or anyone else uploads. For the web pages, see `WCAG_RESULTS.md`.",
        "",
        "A criterion passes only when every kind of PDF passed by every way of testing listed for it. An AI judge's answers count only "
        "when it caught every fault planted for that criterion. The faults planted for VoiceOver were altered copies of real recordings. "
        '"Partly tested" means that some kinds passed and others have no current result. DocketHall\'s public accessibility statement '
        "counts those criteria as not tested.",
        "",
        "| Criterion | Level | Result | Tested | Planted faults caught | Notes |",
        "|---|---|---|---|---|---|",
        *(_line(row, rules[row["id"]], names, rounds) for row in rows),
    ]
    if viewers:
        lines += ["", "## What depends on the program that opens the file", "", viewers]
    lines += ["", "## Kinds of PDF tested", "", *(f"- {name}" for name in names.values()), "",
              "How to repeat the tests: `e2e/a11y/RUNNING.md` in the DocketHall repository."]
    return "\n".join(lines) + "\n"
