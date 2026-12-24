#!/usr/bin/env python3
"""Turn the accessibility tests' results into one report with a line for each WCAG criterion.

Usage:
    python scripts/generate_a11y_evidence.py --input e2e/a11y-results --out artifacts
"""
from __future__ import annotations

import argparse
from collections import Counter
import datetime
import json
import pathlib
import subprocess
from typing import Any


RESULTS = ("Passed", "Partly tested", "Did not pass", "Not tested")


def _git_sha() -> str:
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


CRITERIA = pathlib.Path(__file__).resolve().parent.parent / "e2e" / "a11y" / "criteria.json"


def criterion_results(evidence: dict[str, Any], criteria: list[dict[str, str]]) -> list[dict[str, Any]]:
    """One result for each WCAG criterion. Nothing passes without evidence, or on a check not shown to work.

    A check is shown to work when every fault planted for it was caught (e2e/a11y/faults.js).
    """
    pages = [e for name, e in evidence.items() if name.startswith("state-")]
    faults = [e for name, e in evidence.items() if name.startswith("fault-")]
    broken = [name for name, e in evidence.items() if name.startswith(("state-", "fault-")) and "error" in e]
    if broken:
        raise ValueError(f"These results cannot be read: {', '.join(broken)}")

    results = []
    for criterion in criteria:
        number = criterion["id"]
        tested = [p for p in pages if number in p["criteria"]]
        problems = [{"page": p["state"], "what": q["what"]} for p in tested for q in p["problems"] if q["criterion"] == number]
        planted = [f["caught"] for f in faults if f["criterion"] == number]
        still_to_test = criterion.get("stillToTest", "")
        if problems:
            result = "Did not pass"
        elif not tested or not planted or not all(planted):
            result = "Not tested"
        else:
            result = "Partly tested" if still_to_test else "Passed"
        results.append({
            **criterion, "result": result, "pages": len(tested), "problems": problems,
            "faultsCaught": sum(planted), "faultsPlanted": len(planted),
        })
    return results


def build_report(results: list[dict[str, Any]], sha: str, now_iso: str) -> str:
    counts = Counter(r["result"] for r in results)
    lines = [
        "# WCAG 2.2 Level A and AA: test results",
        "",
        f"**Commit:** `{sha}`  ",
        f"**Tested:** `{now_iso}`  ",
        f"**Criteria:** {len(results)}. " + ", ".join(f"{name}: {counts[name]}" for name in RESULTS) + ".",
        "",
        "These are DocketHall's own automated tests, on test data. They are not an independent audit, and they do not cover what a city uploads.",
        "",
        "| Criterion | Level | Result | Pages and dialogs | Planted faults caught | Notes |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        notes = [f"{p['page']}: {p['what']}" for p in r["problems"][:5]]
        if len(r["problems"]) > 5:
            notes.append(f"and {len(r['problems']) - 5} more")
        if r["result"] == "Partly tested":
            notes.append(f"Still to test: {r['stillToTest']}")
        note = "; ".join(notes).replace("|", "\\|")
        lines.append(
            f"| {r['id']} {r['title']} | {r['level']} | {r['result']} | {r['pages']} "
            f"| {r['faultsCaught']} of {r['faultsPlanted']} | {note} |",
        )
    return "\n".join([*lines, ""])


def main() -> int:
    parser = argparse.ArgumentParser(description="Report the accessibility test results for each WCAG criterion.")
    parser.add_argument("--input", default="e2e/a11y-results", help="Directory containing JSON evidence files")
    parser.add_argument("--out", default="artifacts", help="Output directory")
    args = parser.parse_args()

    sha = _git_sha()
    now_iso = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    evidence = _load_json_dir(pathlib.Path(args.input))
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_out = out_dir / f"a11y-evidence-{sha}.json"
    json_out.write_text(json.dumps({"commit": sha, "generated_at": now_iso, "suites": evidence}, indent=2), encoding="utf-8")

    results = criterion_results(evidence, json.loads(CRITERIA.read_text(encoding="utf-8")))
    (out_dir / "wcag-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    report_out = out_dir / "WCAG_RESULTS.md"
    report_out.write_text(build_report(results, sha, now_iso), encoding="utf-8")

    print(f"Wrote {json_out} ({len(evidence)} suite artifact(s))")
    print(f"Wrote {report_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
