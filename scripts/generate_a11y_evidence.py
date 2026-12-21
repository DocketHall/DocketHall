#!/usr/bin/env python3
"""Aggregate automated accessibility evidence into a unified JSON bundle & VPAT 2.5 draft.

Usage:
    python scripts/generate_a11y_evidence.py --input e2e/test-results/a11y --out artifacts
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import subprocess
from typing import Any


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


def build_vpat_draft(evidence: dict[str, Any], sha: str, now_iso: str) -> str:
    def _has_pass(key: str, predicate=None) -> str:
        ev = evidence.get(key)
        if not isinstance(ev, dict) or "error" in ev:
            return "Needs Human Review"
        if predicate is not None and not predicate(ev):
            return "Needs Human Review"
        return "Supports (automated evidence)"

    def _keyboard_public_ok(ev: dict[str, Any]) -> bool:
        routes = ev.get("publicRoutes") or []
        return bool(routes) and all(
            not r.get("trapDetected")
            and not (r.get("missingFocusIndicators") or [])
            and not (r.get("axIssues") or [])
            for r in routes
        )

    def _keyboard_admin_ok(ev: dict[str, Any]) -> bool:
        routes = ev.get("adminRoutes") or []
        return bool(routes) and all(not (r.get("axIssues") or []) for r in routes)

    def _pdf_gate_ok(ev: dict[str, Any]) -> bool:
        return ev.get("publishPolicy") != "strict" or ev.get("untaggedBlockedStatus") == 422

    contrast_ok = "Needs Human Review"
    if "contrast-live-routes" in evidence and "error" not in evidence["contrast-live-routes"]:
        fails = sum(r.get("failureCount", 0) for r in evidence["contrast-live-routes"].get("results", []))
        contrast_ok = "Supports (automated evidence)" if fails == 0 else f"Partially Supports ({fails} failure(s))"

    reflow_ok = "Needs Human Review"
    if "reflow-zoom" in evidence and "error" not in evidence["reflow-zoom"]:
        fails = sum(1 for r in evidence["reflow-zoom"].get("results", []) if r.get("overflowPx", 0) > 2)
        reflow_ok = "Supports (automated evidence)" if fails == 0 else f"Partially Supports ({fails} overflow(s))"

    spacing_ok = "Needs Human Review"
    if "text-spacing" in evidence and "error" not in evidence["text-spacing"]:
        fails = sum(1 for r in evidence["text-spacing"].get("results", []) if r.get("overflowPx", 0) > 2)
        spacing_ok = "Supports (automated evidence)" if fails == 0 else f"Partially Supports ({fails} overflow(s))"

    lines = [
        "# Draft VPAT 2.5 (WCAG 2.1/2.2 Level AA) — Auto-Populated Evidence",
        "",
        f"**Commit:** `{sha}`  ",
        f"**Generated:** `{now_iso}`  ",
        "**Notice:** This draft aggregates automated CI/Playwright evidence only. Final conformance claims require human/assistive-technology review and an independent Accessibility Conformance Report (ACR).",
        "",
        "| Criterion | Title | Preliminary Status | Evidence Source |",
        "|---|---|---|---|",
        "| 1.1.1 (A) | Non-text Content | Needs Human Review | `axe`, `alt` text meaningfulness requires human check |",
        f"| 1.3.1 (A) | Info and Relationships | {_has_pass('keyboard-and-ax-public', _keyboard_public_ok)} | `axOracle` landmarks, headings, table `<th>` |",
        f"| 1.4.3 (AA) | Contrast (Minimum) | {contrast_ok} | `14-theme-contrast-fuzz.spec.js` |",
        f"| 1.4.10 (AA) | Reflow (320px / 400% zoom) | {reflow_ok} | `13-reflow-visual-a11y.spec.js` |",
        f"| 1.4.12 (AA) | Text Spacing | {spacing_ok} | `13-reflow-visual-a11y.spec.js` |",
        f"| 2.1.1 (A) | Keyboard | {_has_pass('keyboard-and-ax-public', _keyboard_public_ok)} | `12-keyboard-focus-a11y.spec.js` |",
        f"| 2.1.2 (A) | No Keyboard Trap | {_has_pass('keyboard-and-ax-public', _keyboard_public_ok)} | `12-keyboard-focus-a11y.spec.js` |",
        f"| 2.4.1 (A) | Bypass Blocks (Skip Link) | {_has_pass('keyboard-and-ax-public', lambda ev: all(r.get('skipLinkActivated') for r in (ev.get('publicRoutes') or []) if 'skipLinkActivated' in r))} | `12-keyboard-focus-a11y.spec.js` |",
        f"| 2.4.7 (AA) | Focus Visible | {_has_pass('keyboard-and-ax-public', _keyboard_public_ok)} | `12-keyboard-focus-a11y.spec.js` |",
        f"| 2.4.11 (AA) | Focus Not Obscured | {_has_pass('keyboard-and-ax-public', _keyboard_public_ok)} | `12-keyboard-focus-a11y.spec.js` |",
        f"| 2.5.8 (AA) | Target Size (Minimum) | {_has_pass('touch-targets', lambda ev: not (ev.get('failures') or []))} | `13-reflow-visual-a11y.spec.js` |",
        f"| 4.1.2 (A) | Name, Role, Value | {_has_pass('keyboard-and-ax-admin', _keyboard_admin_ok)} | `axOracle` CDP AX-tree |",
        f"| 4.1.3 (AA) | Status Messages | {_has_pass('keyboard-and-ax-admin', _keyboard_admin_ok)} | `installLiveRegionWatcher` |",
        "| PDF/UA-1 | Strict Publish Gate & Tag Tree | " + _has_pass("pdf-live-gate", _pdf_gate_ok) + " | `15-pdf-ua-live.spec.js` + `validate_pdf_ua_tree.py` |",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate consolidated a11y evidence JSON and draft VPAT 2.5.")
    parser.add_argument("--input", default="e2e/test-results/a11y", help="Directory containing JSON evidence files")
    parser.add_argument("--out", default="artifacts", help="Output directory")
    args = parser.parse_args()

    sha = _git_sha()
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    evidence = _load_json_dir(pathlib.Path(args.input))
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_out = out_dir / f"a11y-evidence-{sha}.json"
    json_out.write_text(json.dumps({"commit": sha, "generated_at": now_iso, "suites": evidence}, indent=2), encoding="utf-8")

    vpat_out = out_dir / "VPAT_2.5_DRAFT.md"
    vpat_out.write_text(build_vpat_draft(evidence, sha, now_iso), encoding="utf-8")

    print(f"Wrote {json_out} ({len(evidence)} suite artifact(s))")
    print(f"Wrote {vpat_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
