#!/usr/bin/env python3
"""Deep PDF/UA-1 structural tag-tree & optional veraPDF validator.

Can be run standalone on any PDF file(s):
    python e2e/a11y/tools/validate_pdf_ua_tree.py path/to/doc.pdf --json out.json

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
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any

from pypdf import PdfReader

_API = pathlib.Path(__file__).resolve().parents[3] / "api"
# In the API image this script is alone, and the application is in the folder it is started from
sys.path.insert(0, str(_API) if _API.is_dir() else os.getcwd())

from app.pdf.check_report import is_placeholder_alt, is_placeholder_title  # noqa: E402
from app.pdf.check_tags import analyze_structure  # noqa: E402
from app.pdf.check_worker import inspect_pdf  # noqa: E402
from app.pdf.verapdf import parse_verapdf_json  # noqa: E402

IMAGE_VERAPDF = "/opt/verapdf/verapdf"
# What the upload check finds that this script does not look for itself
_UPLOAD_CHECKS = ("text", "tag_content")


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

    if "/K" in obj:
        _walk_struct(obj.get("/K"), state, visited)


def find_verapdf() -> str | None:
    """The veraPDF program: where VERAPDF_BIN says, where the API image has it, or on PATH."""
    for candidate in (os.environ.get("VERAPDF_BIN", "").strip(), IMAGE_VERAPDF):
        if candidate and os.access(candidate, os.X_OK):
            return candidate
    return shutil.which("verapdf")


def _run_verapdf(pdf_path: pathlib.Path) -> dict[str, Any]:
    binary = find_verapdf()
    if not binary:
        return {"available": False, "compliant": False, "error": "veraPDF was not found. Set VERAPDF_BIN, or pass --skip-verapdf."}
    try:
        proc = subprocess.run(
            [binary, "--flavour", "ua1", "--format", "json", str(pdf_path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": True, "compliant": False, "error": f"veraPDF did not finish: {exc}"}
    return parse_verapdf_json(proc.stdout)


def validate_pdf(pdf_path: pathlib.Path, *, use_verapdf: bool = True) -> dict[str, Any]:  # noqa: C901, PLR0912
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
        structure = analyze_structure(reader)
        state["table_count"] = len(structure["tables"])
        # Every table the app generates is a data table, but one row has nothing for a header to head
        state["tables_without_th"] = sum(1 for t in structure["tables"] if len(t["rows"]) > 1 and not t["headers"])
        state["figure_count"] = len(structure["figures"])
        state["figures_without_alt"] = sum(1 for f in structure["figures"] if is_placeholder_alt(f["alt"] or ""))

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
    elif is_placeholder_title(title):
        issues.append(f'The title "{title}" is a file or template name')
    if not lang:
        issues.append("Missing PDF /Lang catalog entry")
    if not display_doc_title:
        issues.append("Missing /ViewerPreferences /DisplayDocTitle true")
    if state["tables_without_th"] > 0:
        issues.append(f"{state['tables_without_th']} table(s) missing TH header cells")
    if state["figures_without_alt"] > 0:
        issues.append(f"{state['figures_without_alt']} figure(s) without a usable /Alt text")
    if skipped_headings:
        issues.append(f"Skipped heading levels: {', '.join(skipped_headings)}")

    issues += [
        c["detail"] for c in inspect_pdf(raw, pdf_path.name)["checks"] if c["id"] in _UPLOAD_CHECKS and c["status"] != "pass"
    ]

    verapdf = _run_verapdf(pdf_path) if use_verapdf else {"skipped": True}
    if use_verapdf and not verapdf["compliant"]:
        issues.append(verapdf.get("error") or f"veraPDF PDF/UA-1 failed ({verapdf['failed_rules']} rule(s))")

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
    parser.add_argument("--skip-verapdf", action="store_true", help="Leave out veraPDF, when it is run on its own")
    args = parser.parse_args()

    results = [validate_pdf(pathlib.Path(p), use_verapdf=not args.skip_verapdf) for p in args.pdfs]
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
