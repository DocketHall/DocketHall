#!/usr/bin/env python3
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

r"""Static AST security guard for DocketHall CI.

Detects recurring vulnerability classes audited across security hardening rounds:
  1. Sensitive backup/infra endpoints missing require_infra_admin or require_not_demo_mode.
  2. Binary/PDF/ZIP Response objects with raw subscript interpolation in Content-Disposition
     or missing X-Content-Type-Options: nosniff.
  3. Weak URL validators using startswith("http") without urlparse/validate_public_url.
  4. Naive email-list splitting with `"@" in` instead of a strict email validator.
  5. Unbounded `str` fields in Pydantic BaseModel subclasses in audited modules.
  6. Raw `urllib.request.urlopen` calls outside explicitly allowlisted modules.
  7. Dangerous dynamic execution primitives (`eval`, `exec`, `pickle.loads`, `shell=True`).
  8. Unbounded `Form(...)` string parameters missing `max_length=...`.
  9. Unbounded line-by-line iteration over HTTP/SSE responses (`for ... in resp:`).
 10. Frontend URL checks using raw `/^https?:\/\//i.test(...)` instead of `safeHttpUrl`.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_APP = ROOT / "api" / "app"
WEB_SRC = ROOT / "web" / "src"

# Modules whose Pydantic input models have been audited for bounded string fields.
BOUNDED_MODEL_MODULES = {
    "ai_assistant/routes.py",
    "auth.py",
    "backup/archive.py",
    "backup/offsite_and_demo.py",
    "calendar_mod.py",
    "codification/url_discovery.py",
    "directory.py",
    "forms.py",
    "gallery.py",
    "integrations.py",
    "my_account.py",
    "pages.py",
    "payments/bills.py",
    "payments/stripe_routes.py",
    "tenancy.py",
}

# Modules explicitly allowlisted to call urllib.request.urlopen (hardcoded vendor hosts / OIDC / SSRF wrapper).
URLOPEN_ALLOWLIST = {
    "ai_assistant/providers.py",
    "external_search.py",
    "integrations.py",
    "payments/schema.py",
    "sso.py",
    "updates.py",
}

# Backup routes requiring infra-admin authorization and/or demo-mode guard.
BACKUP_INFRA_ROUTES = {
    "backup/archive.py": {"export_archive", "import_archive"},
    "backup/offsite_and_demo.py": {
        "get_backup_policy",
        "download_offsite_snapshot",
        "update_backup_policy",
        "trigger_offsite_backup",
    },
}

BACKUP_NO_DEMO_ROUTES = {
    "backup/archive.py": {"update_backup_settings", "export_archive", "import_archive"},
    "backup/offsite_and_demo.py": {
        "update_backup_policy",
        "trigger_offsite_backup",
        "trigger_retention_policies",
        "seed_demo_city_data",
    },
}


def _rel(path: Path) -> str:
    return path.relative_to(API_APP).as_posix()


def _is_str_annotation(ann: ast.AST | None) -> bool:
    """Return True if annotation is `str` or `str | None` / `Optional[str]`."""
    if ann is None:
        return False
    if isinstance(ann, ast.Name) and ann.id == "str":
        return True
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        sides = [ann.left, ann.right]
        has_str = any(isinstance(s, ast.Name) and s.id == "str" for s in sides)
        has_none = any(isinstance(s, ast.Constant) and s.value is None for s in sides)
        return has_str and has_none
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Optional":
        return isinstance(ann.slice, ast.Name) and ann.slice.id == "str"
    return False


def _has_field_max_length(value: ast.AST | None, func_name: str = "Field") -> bool:
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if not (isinstance(func, ast.Name) and func.id == func_name):
        return False
    return any(kw.arg == "max_length" for kw in value.keywords)


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        parts: list[str] = []
        cur: ast.AST = node.func
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def check_file(path: Path) -> list[str]:
    rel = _rel(path)
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    findings: list[str] = []

    # 1. Backup route auth & demo-mode guards
    infra_funcs = BACKUP_INFRA_ROUTES.get(rel, set())
    no_demo_funcs = BACKUP_NO_DEMO_ROUTES.get(rel, set())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in infra_funcs:
                fn_src = ast.get_source_segment(src, node) or ""
                if "Depends(require_infra_admin)" not in fn_src:
                    findings.append(
                        f"{rel}:{node.lineno}: {node.name} must require Depends(require_infra_admin)"
                    )
            if node.name in no_demo_funcs:
                fn_src = ast.get_source_segment(src, node) or ""
                if "require_not_demo_mode(" not in fn_src:
                    findings.append(
                        f"{rel}:{node.lineno}: {node.name} must call require_not_demo_mode(...)"
                    )

            # 3. Weak URL validators
            if "url" in node.name.lower() and any(
                tok in node.name.lower() for tok in ("clean", "valid", "check", "safe")
            ):
                fn_src = ast.get_source_segment(src, node) or ""
                if (
                    'startswith("http://' in fn_src or "startswith('http://" in fn_src
                ) and "urlparse(" not in fn_src and "validate_public_url" not in fn_src and "_validate_and_resolve_public_url" not in fn_src:
                    # Relative-path quick links that allow `/` plus http(s) are okay if they check control chars
                    if 'val.startswith("/")' not in fn_src:
                        findings.append(
                            f"{rel}:{node.lineno}: {node.name} uses weak startswith('http') URL check without urlparse()"
                        )

    # 2. Content-Disposition raw subscript interpolation & PDF/ZIP nosniff
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            cname = _call_name(node)

            # 6. Raw urllib.request.urlopen outside allowlist
            if cname == "urllib.request.urlopen" and rel not in URLOPEN_ALLOWLIST:
                findings.append(
                    f"{rel}:{node.lineno}: raw urllib.request.urlopen() outside allowlist; use ssrf_safe_urlopen()"
                )

            # 7. Dangerous primitives
            if cname in ("eval", "exec", "pickle.loads", "pickle.load"):
                findings.append(f"{rel}:{node.lineno}: dangerous call {cname}() is forbidden")
            if cname.startswith("subprocess.") and any(
                kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in node.keywords
            ):
                findings.append(f"{rel}:{node.lineno}: {cname}(..., shell=True) is forbidden")

            # Response / StreamingResponse / FileResponse checks
            if cname in ("Response", "StreamingResponse", "FileResponse"):
                media_type = None
                headers_node = None
                for kw in node.keywords:
                    if kw.arg == "media_type" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        media_type = kw.value.value.lower()
                    elif kw.arg == "headers":
                        headers_node = kw.value

                if isinstance(headers_node, ast.Dict):
                    header_keys: dict[str, ast.AST] = {}
                    for k, v in zip(headers_node.keys, headers_node.values):
                        if isinstance(k, ast.Constant) and isinstance(k.value, str):
                            header_keys[k.value.lower()] = v

                    if media_type in ("application/pdf", "application/zip"):
                        if "x-content-type-options" not in header_keys:
                            findings.append(
                                f"{rel}:{node.lineno}: {cname}(media_type={media_type!r}) missing X-Content-Type-Options: nosniff"
                            )

                    cd_val = header_keys.get("content-disposition")
                    if isinstance(cd_val, ast.JoinedStr):
                        for part in cd_val.values:
                            if isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Subscript):
                                findings.append(
                                    f"{rel}:{node.lineno}: Content-Disposition interpolates raw subscript without sanitization"
                                )

    # 4. Naive email-list splitting (`"@" in` inside list comprehension over split)
    for node in ast.walk(tree):
        if isinstance(node, ast.ListComp):
            comp_src = ast.get_source_segment(src, node) or ""
            if '"@" in' in comp_src or "'@' in" in comp_src:
                if "re.split(" in comp_src or ".split(" in comp_src:
                    findings.append(
                        f"{rel}:{node.lineno}: naive email-list splitting using '@' check; use strict email validator"
                    )

    # 5. Unbounded Pydantic BaseModel str fields in audited modules
    if rel in BOUNDED_MODEL_MODULES:
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                base_names = {
                    (b.id if isinstance(b, ast.Name) else b.attr if isinstance(b, ast.Attribute) else "")
                    for b in node.bases
                }
                if "BaseModel" not in base_names:
                    continue
                for stmt in node.body:
                    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                        if _is_str_annotation(stmt.annotation) and not _has_field_max_length(stmt.value):
                            findings.append(
                                f"{rel}:{stmt.lineno}: {node.name}.{stmt.target.id} is an unbounded str field; add Field(..., max_length=...)"
                            )

    # 8. Unbounded Form(...) string parameters across all route handlers
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args.args
            defaults = node.args.defaults
            offset = len(args) - len(defaults)
            for idx, default in enumerate(defaults):
                if isinstance(default, ast.Call) and _call_name(default) == "Form":
                    arg = args[offset + idx]
                    if _is_str_annotation(arg.annotation) and not _has_field_max_length(default, "Form"):
                        findings.append(
                            f"{rel}:{arg.lineno}: {node.name}({arg.arg}) uses unbounded Form(...) string; add max_length=..."
                        )

    # 9. Unbounded iteration over HTTP/SSE response objects (`for ... in resp:`)
    for node in ast.walk(tree):
        if isinstance(node, ast.With):
            urlopen_vars: set[str] = set()
            for item in node.items:
                if isinstance(item.context_expr, ast.Call):
                    cname = _call_name(item.context_expr)
                    if cname in ("urllib.request.urlopen", "ssrf_safe_urlopen") and isinstance(item.optional_vars, ast.Name):
                        urlopen_vars.add(item.optional_vars.id)
            if urlopen_vars:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.For) and isinstance(sub.iter, ast.Name) and sub.iter.id in urlopen_vars:
                        findings.append(
                            f"{rel}:{sub.lineno}: unbounded `for ... in {sub.iter.id}:` over HTTP response; read with explicit byte cap"
                        )
    if rel == "ai_assistant/providers.py":
        for node in ast.walk(tree):
            if isinstance(node, ast.For) and isinstance(node.iter, ast.Name) and node.iter.id == "resp":
                findings.append(
                    f"{rel}:{node.lineno}: unbounded `for ... in resp:` over SSE stream; use bounded readline()"
                )

    return findings


_RAW_HTTP_TEST_RE = re.compile(r"/\^https\?:\\/\\//i\.test\(")


def check_frontend_file(path: Path) -> list[str]:
    rel = path.relative_to(ROOT).as_posix()
    if rel.endswith("safeUrl.js") or ".test." in path.name or "__tests__" in path.parts:
        return []
    src = path.read_text(encoding="utf-8")
    findings: list[str] = []
    for lineno, line in enumerate(src.splitlines(), start=1):
        if _RAW_HTTP_TEST_RE.search(line):
            findings.append(
                f"{rel}:{lineno}: inline /^https?:\\/\\//i.test(...) URL check; use safeHttpUrl() from safeUrl.js"
            )
    return findings


def main() -> int:
    all_findings: list[str] = []
    for path in sorted(API_APP.rglob("*.py")):
        all_findings.extend(check_file(path))
    if WEB_SRC.is_dir():
        for ext in ("*.js", "*.jsx"):
            for path in sorted(WEB_SRC.rglob(ext)):
                all_findings.extend(check_frontend_file(path))

    if all_findings:
        print("Security guard check FAILED with the following findings:", file=sys.stderr)
        for item in all_findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print("Security guard check PASSED (0 findings).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
