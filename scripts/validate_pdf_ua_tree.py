#!/usr/bin/env python3
"""Deep PDF/UA-1 structural tag-tree & optional veraPDF validator.

Can be run standalone on any PDF file(s):
    python scripts/validate_pdf_ua_tree.py path/to/doc.pdf --json out.json

Checks:
  - /MarkInfo << /Marked true >> + /StructTreeRoot
  - /Lang, /Title, /ViewerPreferences << /DisplayDocTitle true >>
  - Logical heading order inside /StructTreeRoot (no skipped levels)
  - Table nodes contain TH header cells
  - Figure nodes expose a real /Alt description (not empty and not "...")
  - Runs `verapdf --flavour ua1 --format json` automatically if available
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import shutil
import subprocess
import sys
from typing import Any

from pypdf import PdfReader


def _resolve(obj: Any) -> Any:
    try:
        return obj.get_object()
    except Exception:
        return obj


def _walk_struct(node: Any, state: dict[str, Any], visited: set[int]) -> None:  # noqa: C901
    if isinstance(node, list):
        for child in node:
            _walk_struct(child, state, visited)
        return
    obj = _resolve(node)
    if not isinstance(obj, dict):
        return
    oid = id(obj)
    if oid in visited:
        return
    visited.add(oid)

    role = str(obj.get("/S") or "").lstrip("/")
    if role:
        state["role_counts"][role] = state["role_counts"].get(role, 0) + 1
    if role in ("H1", "H2", "H3", "H4", "H5", "H6"):
        state["headings"].append(int(role[1]))
    elif role == "Table":
        state["table_count"] += 1
        sub_state = {"has_th": False}
        _check_table_has_th(obj.get("/K"), sub_state, set())
        # Every table the app generates is a data table; layout must not be tagged as one.
        if not sub_state["has_th"]:
            state["tables_without_th"] += 1
    elif role == "Figure":
        state["figure_count"] += 1
        alt = str(obj.get("/Alt") or "").strip()
        if not alt.strip(". \u2026"):  # WeasyPrint writes "..." when it has no description
            state["figures_without_alt"] += 1

    if "/K" in obj:
        _walk_struct(obj.get("/K"), state, visited)


def _check_table_has_th(node: Any, out: dict[str, bool], visited: set[int]) -> None:
    if out["has_th"]:
        return
    if isinstance(node, list):
        for child in node:
            _check_table_has_th(child, out, visited)
        return
    obj = _resolve(node)
    if not isinstance(obj, dict):
        return
    if id(obj) in visited:
        return
    visited.add(id(obj))
    if str(obj.get("/S") or "").lstrip("/") == "TH":
        out["has_th"] = True
        return
    if "/K" in obj:
        _check_table_has_th(obj.get("/K"), out, visited)


def _run_verapdf(pdf_path: pathlib.Path) -> dict[str, Any]:
    if not shutil.which("verapdf"):
        return {"available": False}
    try:
        proc = subprocess.run(
            ["verapdf", "--flavour", "ua1", "--format", "json", str(pdf_path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
        jobs = data.get("report", {}).get("jobs", [])
        vr = jobs[0].get("validationResult", {}) if jobs else {}
        return {
            "available": True,
            "compliant": bool(vr.get("compliant")),
            "failed_rules": vr.get("details", {}).get("failedRules", 0),
            "passed_rules": vr.get("details", {}).get("passedRules", 0),
        }
    except Exception as exc:
        return {"available": True, "error": str(exc)}


def validate_pdf(pdf_path: pathlib.Path) -> dict[str, Any]:  # noqa: C901
    raw = pdf_path.read_bytes()
    reader = PdfReader(io.BytesIO(raw))
    root = _resolve(reader.trailer.get("/Root")) or {}
    meta = reader.metadata or {}

    mark_info = _resolve(root.get("/MarkInfo")) or {}
    is_marked = bool(mark_info.get("/Marked"))
    has_struct = "/StructTreeRoot" in root
    lang = str(root.get("/Lang") or "").strip()
    title = str(meta.get("/Title") or "").strip()
    vp = _resolve(root.get("/ViewerPreferences")) or {}
    display_doc_title = bool(vp.get("/DisplayDocTitle"))

    state: dict[str, Any] = {
        "role_counts": {},
        "headings": [],
        "table_count": 0,
        "tables_without_th": 0,
        "figure_count": 0,
        "figures_without_alt": 0,
    }
    if has_struct:
        _walk_struct(root.get("/StructTreeRoot"), state, set())

    skipped_headings: list[str] = []
    if state["headings"] and state["headings"][0] != 1:
        skipped_headings.append(f"starts-at-H{state['headings'][0]}")
    for i in range(1, len(state["headings"])):
        prev, curr = state["headings"][i - 1], state["headings"][i]
        if curr - prev > 1:
            skipped_headings.append(f"H{prev}->H{curr}")

    issues: list[str] = []
    if not (is_marked and has_struct):
        issues.append("PDF is not fully tagged (missing /MarkInfo Marked=true or /StructTreeRoot)")
    if not title:
        issues.append("Missing PDF /Title metadata")
    if not lang:
        issues.append("Missing PDF /Lang catalog entry")
    if not display_doc_title:
        issues.append("Missing /ViewerPreferences /DisplayDocTitle true")
    if state["tables_without_th"] > 0:
        issues.append(f"{state['tables_without_th']} table(s) missing TH header cells")
    if state["figures_without_alt"] > 0:
        issues.append(f"{state['figures_without_alt']} figure(s) missing /Alt text")
    if skipped_headings:
        issues.append(f"Skipped heading levels: {', '.join(skipped_headings)}")

    verapdf = _run_verapdf(pdf_path)
    if verapdf.get("available") and verapdf.get("compliant") is False:
        issues.append(f"veraPDF PDF/UA-1 failed ({verapdf.get('failed_rules')} rule(s))")

    return {
        "file": pdf_path.name,
        "pages": len(reader.pages),
        "is_marked": is_marked,
        "has_struct_tree": has_struct,
        "title": title,
        "lang": lang,
        "display_doc_title": display_doc_title,
        "structure": state,
        "skipped_headings": skipped_headings,
        "verapdf": verapdf,
        "issues": issues,
        "passed": len(issues) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate PDF/UA-1 tag tree structure.")
    parser.add_argument("pdfs", nargs="+", help="One or more PDF file paths")
    parser.add_argument("--json", dest="json_out", help="Optional path to write JSON report")
    args = parser.parse_args()

    results = [validate_pdf(pathlib.Path(p)) for p in args.pdfs]
    report = {
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "failed": sum(1 for r in results if not r["passed"]),
        "results": results,
    }
    if args.json_out:
        out_path = pathlib.Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
