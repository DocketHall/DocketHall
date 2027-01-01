#!/usr/bin/env python3
"""Turn the accessibility tests' results into one report with a line for each WCAG criterion.

Usage:
    python e2e/a11y/tools/generate_a11y_evidence.py --input e2e/a11y-results --out artifacts

With --publish it also saves the results that DocketHall and docs/ACCESSIBILITY_STATEMENT.md show.

With --pdf-samples it reports on the PDFs that DocketHall makes instead, and leaves the web results alone.
See e2e/a11y/tools/pdf_a11y_results.py.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
import pathlib
import subprocess
import time
from typing import Any


RESULTS = ("Passed", "Partly tested", "Did not pass", "Does not apply", "Not tested")

# The ways to test, by the names criteria.json uses, and the kind of evidence file each one saves
WAYS = {"page": "in a browser", "judge": "by reading it (AI judge)", "screen reader": "with VoiceOver"}
FILES = {"page": "state-", "judge": "judge-", "screen reader": "voiceover-"}


def _git_sha() -> str:
    if os.environ.get("A11Y_COMMIT"):  # inside a container, which has no git
        return os.environ["A11Y_COMMIT"]
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _load_json_dir(input_dir: pathlib.Path) -> dict[str, Any]:
    bundle: dict[str, Any] = {}
    if not input_dir.exists():
        return bundle
    for path in sorted(input_dir.glob("*.json")):
        try:
            bundle[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            bundle[path.stem] = {"error": str(exc)}
    return bundle


E2E = pathlib.Path(__file__).resolve().parents[2]
CRITERIA = E2E / "a11y" / "criteria.json"
VOICEOVER = E2E / "voiceover" / "results.json"  # from e2e/voiceover/run-in-vm.sh, because VoiceOver cannot run in CI
# Who gave the answers in e2e/a11y/answers.json. e2e/a11y/judging.js adds each round.
JUDGE = " and ".join(dict.fromkeys(r["judge"] for r in json.loads((E2E / "a11y" / "judges.json").read_text(encoding="utf-8"))["rounds"]))
# What DocketHall shows to residents, and the project's own statement.
PUBLISHED = E2E.parent / "api/app/modules/communications/pages/accessibility_results.json"
STATEMENT = E2E.parent / "docs/ACCESSIBILITY_STATEMENT.md"
TABLE_START = "<!-- test results: written by e2e/a11y/tools/generate_a11y_evidence.py --publish -->"
TABLE_END = "<!-- end of test results -->"


def load_voiceover(path: pathlib.Path) -> dict[str, Any] | None:
    """The last saved run of the VoiceOver tests, or None if there is none. A damaged file is an error."""
    if not path.exists():
        return None
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
        return {key: run[key] for key in ("tested", "macOS", "browser", "commit", "appBuilt", "evidence")}
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"The VoiceOver results in {path} cannot be read: {exc!r}") from exc


def voiceover_line(run: dict[str, Any] | None) -> str:
    if run is None:
        used = "not used."
    else:
        used = (
            f"used on {run['tested'][:10]}, on macOS {run['macOS']} with {run['browser']}, at commit `{run['commit']}` "
            f"(app built {run['appBuilt']})."
        )
    return f"**VoiceOver:** {used} Windows screen readers, such as NVDA and JAWS, were not tested."


def criterion_results(evidence: dict[str, Any], criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One result for each WCAG criterion. Nothing passes without evidence, or on a check not shown to work.

    A criterion says which ways of testing it `needs`. It passes when every one of them was used and found
    nothing. A way counts once every fault planted for it was caught.
    """
    broken = [name for name, e in evidence.items() if name.startswith((*FILES.values(), "fault-")) and "error" in e]
    if broken:
        raise ValueError(f"These results cannot be read: {', '.join(broken)}")
    tested = {way: [e for name, e in evidence.items() if name.startswith(prefix)] for way, prefix in FILES.items()}
    faults = [e for name, e in evidence.items() if name.startswith("fault-")]

    results = []
    for criterion in criteria:
        number = criterion["id"]
        if "doesNotApply" in criterion:
            results.append({**criterion, "result": "Does not apply", "ways": [], "missing": [], "pages": 0, "problems": [], "faultsCaught": 0, "faultsPlanted": 0})
            continue
        used, problems, places, planted = [], [], set(), []
        for way in criterion["needs"]:
            ran = [e for e in tested[way] if number in e["criteria"]]
            caught = [f["caught"] for f in faults if f["criterion"] == number and f.get("way", "page") == way]
            problems += [{"page": e["state"], "what": q["what"]} for e in ran for q in e["problems"] if q["criterion"] == number]
            waiting = any(number in e.get("waiting", []) for e in ran)
            places |= {e["state"] for e in ran}
            planted += caught
            if ran and caught and all(caught) and not waiting:
                used.append(way)
        missing = [way for way in criterion["needs"] if way not in used]
        not_judged = sorted({i["evidence"] for e in tested["judge"] for i in e.get("items", []) if i["criterion"] == number})
        if problems:
            result = "Did not pass"
        elif missing:
            result = "Partly tested" if used else "Not tested"
        else:
            result = "Passed"
        results.append({
            **criterion, "result": result, "ways": used, "missing": missing, "pages": len(places), "problems": problems,
            "faultsCaught": sum(planted), "faultsPlanted": len(planted), "notJudged": not_judged,
        })
    return results


def count_lines(results: list[dict[str, Any]]) -> list[str]:
    """How many criteria of each version of WCAG have each result."""
    lines = []
    for version, rows in (("2.2", results), ("2.1", [r for r in results if r.get("newIn") != "2.2"])):
        counts = Counter(r["result"] for r in rows)
        lines.append(f"**WCAG {version}:** {len(rows)} criteria. " + ", ".join(f"{name}: {counts[name]}" for name in RESULTS) + ".  ")
    return lines


def build_report(results: list[dict[str, Any]], sha: str, now_iso: str, voiceover: dict[str, Any] | None = None) -> str:
    lines = [
        "# WCAG 2.2 Level A and AA: test results",
        "",
        f"**Commit:** `{sha}`  ",
        f"**Tested:** `{now_iso}`  ",
        *count_lines(results),
        f"{voiceover_line(voiceover)}  ",
        f"**AI judge:** {JUDGE} read the words and pictures that no script can judge. No person has checked its answers.",
        "",
        "These are DocketHall's own automated tests, on test data. They are not an independent audit, and they do not cover what a city uploads.",
        "",
        "WCAG 2.2 adds the criteria marked \"new in 2.2\". WCAG 2.1 also has 4.1.1 Parsing, which is not counted here: WCAG 2.2 removed it, "
        "and W3C now treats it as always met by HTML pages.",
        "",
        "| Criterion | Level | Result | Tested | Pages and tasks | Planted faults caught | Notes |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        notes = [f"{p['page']}: {p['what']}" for p in r["problems"][:5]]
        if len(r["problems"]) > 5:
            notes.append(f"and {len(r['problems']) - 5} more")
        if r["result"] == "Partly tested":
            notes.append(f"Still to test {' and '.join(WAYS[way] for way in r['missing'])}")
        if r.get("notJudged"):
            notes.append(f"New words that nobody has judged yet: {len(r['notJudged'])}, such as: {' '.join(r['notJudged'][0].split())}")
        if r["result"] == "Does not apply":
            notes.append(r["doesNotApply"])
        note = "; ".join(notes).replace("|", "\\|")
        new = f" (new in {r['newIn']})" if "newIn" in r else ""
        lines.append(
            f"| {r['id']} {r['title']}{new} | {r['level']} | {r['result']} | {', '.join(WAYS[way] for way in r['ways'])} | {r['pages']} "
            f"| {r['faultsCaught']} of {r['faultsPlanted']} | {note} |",
        )
    return "\n".join([*lines, ""])


def to_publish(results: list[dict[str, Any]], sha: str, now_iso: str, voiceover: dict[str, Any] | None = None) -> dict[str, Any]:
    """The results as DocketHall shows them to residents. What was tested only in part counts as not tested."""
    rows = []
    for r in results:
        result, note = r["result"], r.get("doesNotApply", "")
        if result == "Did not pass":
            note = r.get("failure", "")
            if not note:
                raise ValueError(f"{r['id']} did not pass. Say what that means for a person using the site, as \"failure\" in {CRITERIA.name}.")
        elif result in ("Partly tested", "Not tested"):
            result, note = "Not tested", f"Still to test {' and '.join(WAYS[way] for way in r['missing'])}." if r["ways"] else ""
        rows.append({
            "id": r["id"], "title": r["title"], "level": r["level"], "new_in_2_2": r.get("newIn") == "2.2",
            "result": result, "tested": [WAYS[way] for way in r["ways"]], "places": r["pages"], "note": note,
        })
    heard = f"macOS {voiceover['macOS']} with {voiceover['browser']}" if voiceover else ""
    return {"tested_at": now_iso, "version": sha, "judge": JUDGE, "voiceover": heard, "criteria": rows}


def published_table(saved: dict[str, Any]) -> str:
    """The saved results as they stand in the accessibility statement of the project."""
    counts = {
        name: Counter(r["result"] for r in rows)
        for name, rows in (("2.2", saved["criteria"]), ("2.1", [r for r in saved["criteria"] if not r["new_in_2_2"]]))
    }
    kinds = ("Passed", "Did not pass", "Does not apply", "Not tested")
    lines = [
        f"Tested on {saved['tested_at'][:10]} (UTC), at commit `{saved['version']}`.",
        "",
        "| Level A and AA criteria | " + " | ".join(kinds) + " | Total |",
        "|---|" + "---|" * (len(kinds) + 1),
        *(f"| WCAG {name} | {' | '.join(str(c[kind]) for kind in kinds)} | {sum(c.values())} |" for name, c in counts.items()),
        "",
        "| Criterion | Level | Result | How it was tested | Pages and tasks | Notes |",
        "|---|---|---|---|---|---|",
    ]
    for r in saved["criteria"]:
        new = " (new in 2.2)" if r["new_in_2_2"] else ""
        lines.append(f"| {r['id']} {r['title']}{new} | {r['level']} | {r['result']} | {', '.join(r['tested'])} | {r['places'] or ''} | {r['note']} |")
    return "\n".join(lines)


def with_table(statement: str, saved: dict[str, Any]) -> str:
    """The project's statement with the table of the saved results in its place."""
    before, rest = statement.split(TABLE_START)
    _, after = rest.split(TABLE_END)
    return f"{before}{TABLE_START}\n{published_table(saved)}\n{TABLE_END}{after}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Report the accessibility test results for each WCAG criterion.")
    parser.add_argument("--input", default="e2e/a11y-results", help="Directory containing JSON evidence files")
    parser.add_argument("--voiceover", default=str(VOICEOVER), help="The saved results of the VoiceOver tests")
    parser.add_argument("--out", default="artifacts", help="Output directory")
    parser.add_argument("--publish", action="store_true", help="Also save the results that DocketHall and its accessibility statement show")
    parser.add_argument("--pdf-samples", help="Report on the sample PDFs in this directory, not on the web tests")
    args = parser.parse_args()

    sha = _git_sha()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if args.pdf_samples:
        import pdf_a11y_results  # needs the API's requirements, which the web report does not

        pdf_a11y_results.run(pathlib.Path(args.pdf_samples), pathlib.Path(args.out), sha, now_iso, args.publish)
        return 0
    voiceover = load_voiceover(pathlib.Path(args.voiceover))
    evidence = {**_load_json_dir(pathlib.Path(args.input)), **(voiceover["evidence"] if voiceover else {})}
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_out = out_dir / f"a11y-evidence-{sha}.json"
    json_out.write_text(json.dumps({"commit": sha, "generated_at": now_iso, "suites": evidence}, indent=2), encoding="utf-8")

    results = criterion_results(evidence, json.loads(CRITERIA.read_text(encoding="utf-8")))
    (out_dir / "wcag-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    report_out = out_dir / "WCAG_RESULTS.md"
    report_out.write_text(build_report(results, sha, now_iso, voiceover), encoding="utf-8")

    print(f"Wrote {json_out} ({len(evidence)} suite artifact(s))")
    print(f"Wrote {report_out}")
    if args.publish:
        saved = to_publish(results, sha, now_iso, voiceover)
        PUBLISHED.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8")
        STATEMENT.write_text(with_table(STATEMENT.read_text(encoding="utf-8"), saved), encoding="utf-8")
        print(f"Wrote {PUBLISHED}\nWrote {STATEMENT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
