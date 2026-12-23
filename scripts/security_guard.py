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
  5. Unbounded `str` fields in Pydantic BaseModel subclasses across all backend modules.
  6. Raw `urllib.request.urlopen` calls outside explicitly allowlisted modules.
  7. Dangerous dynamic execution primitives (`eval`, `exec`, `pickle.loads`, `shell=True`).
  8. Unbounded `Form(...)` string parameters missing `max_length=...` (positional, kwonly, or Annotated).
  9. Unbounded line-by-line iteration over HTTP/SSE responses (`for ... in resp:`).
 10. Frontend URL checks using raw `/^https?:\/\//i.test(...)` or inline `startsWith('/')` instead of `safeHttpUrl`.
 11. Unbounded `list[str]` elements in Pydantic BaseModel subclasses across all backend modules.
 12. Blocking PDF/OCR/subprocess calls directly inside `async def` handlers without `run_in_threadpool`.
 13. Frontend dangerous DOM/eval sinks (`dangerouslySetInnerHTML`, `.innerHTML`, `eval(`, `new Function(`).
 14. Frontend unvalidated `window.location.href = ...` redirects without `safeHttpUrl()`.
 15. Required rate-limit coverage for `/api/change-password` and `/api/records/public/files/{id}/download`.
 16. Unbounded complex (`dict`, `list[...]`, `list[...] | str`) Pydantic BaseModel fields missing `max_length`.
 17. Unbounded `float` Pydantic BaseModel fields missing `allow_inf_nan=False`.
 18. Unbounded `str` query parameters on `/public` route handlers missing `Query(..., max_length=...)`.
 19. Production & demo Nginx parity for `heavy_pdf` agenda PDFs and SSE `/api/ai/public/command/stream`.
 20. Raw `.put_object(` calls in transactional upload handlers instead of `staged_object(...)`.
 21. Legacy `_EMAIL_RE` regexes in `api/app/` (must use canonical `EmailStr` / `validate_optional_email`).
 22. `Depends(require_not_demo_mode)` dependency usage (must call `require_not_demo_mode()` or use middleware).
 23. Structural Demo-Mode invariants in `main.py` and `ai_assistant/tool_helpers.py`.
 24. Public AI command audit-log suppression (`if not public_mode: record_audit(...)`).
 25. Scheduled/background job `is_demo_mode` & `is_module_enabled` invariants.
 26. Admin/infra mutating endpoints must emit `record_audit(...)`.
 27. Row-locking (`FOR UPDATE` / `SKIP LOCKED`) invariants on critical payment & user mutations.
 28. Unbounded `threading.Thread(...)` spawning in `api/app/` (must use bounded `ThreadPoolExecutor`).
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_APP = ROOT / "api" / "app"
WEB_SRC = ROOT / "web" / "src"

BOUNDED_TYPE_NAMES = {
    "ShortStr",
    "NameStr",
    "TitleStr",
    "UrlStr",
    "EmailStr",
    "TextStr",
    "LongTextStr",
    "BoundedStrList",
    "BoundedUrlList",
}

# The only modules that may call urllib.request.urlopen: the shared client and the SSRF wrapper.
URLOPEN_ALLOWLIST = {
    "external_search.py",
    "http_client.py",
}

# Modules allowed to open a request without the SSRF checks, because the host is a fixed vendor.
VENDOR_HOST_ALLOWLIST = {
    "ai_assistant/providers.py",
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
    if isinstance(ann, ast.Name):
        if ann.id in BOUNDED_TYPE_NAMES:
            return False
        return ann.id == "str"
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        sides = [ann.left, ann.right]
        has_str = any(isinstance(s, ast.Name) and s.id == "str" for s in sides)
        has_none = any(isinstance(s, ast.Constant) and s.value is None for s in sides)
        return has_str and has_none
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Optional":
        return isinstance(ann.slice, ast.Name) and ann.slice.id == "str"
    return False


def _is_unbounded_list_str_annotation(ann: ast.AST | None) -> bool:
    """Return True if annotation is `list[str]` (or `list[str] | None` / `Optional[list[str]]`) without Annotated Field bounds."""
    if ann is None:
        return False
    target = ann
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        sides = [ann.left, ann.right]
        non_none = [s for s in sides if not (isinstance(s, ast.Constant) and s.value is None)]
        if len(non_none) != 1:
            return False
        target = non_none[0]
    elif isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Optional":
        target = ann.slice
    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and target.value.id in ("list", "List"):
        return isinstance(target.slice, ast.Name) and target.slice.id == "str"
    return False


def _unwrap_optional(ann: ast.AST | None) -> ast.AST | None:
    if ann is None:
        return None
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        sides = [ann.left, ann.right]
        non_none = [s for s in sides if not (isinstance(s, ast.Constant) and s.value is None)]
        if len(non_none) == 1:
            return non_none[0]
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Optional":
        return ann.slice
    return ann


def _is_float_annotation(ann: ast.AST | None) -> bool:
    target = _unwrap_optional(ann)
    return isinstance(target, ast.Name) and target.id == "float"


def _is_complex_collection_annotation(ann: ast.AST | None) -> bool:
    """Return True if annotation is dict, dict[...], list[...], or union containing list/dict."""
    if ann is None:
        return False
    if isinstance(ann, ast.Name):
        if ann.id in BOUNDED_TYPE_NAMES:
            return False
        return ann.id in ("dict", "Dict", "list", "List")
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        return _is_complex_collection_annotation(ann.left) or _is_complex_collection_annotation(ann.right)
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name):
        if ann.value.id == "Optional":
            return _is_complex_collection_annotation(ann.slice)
        if ann.value.id in ("dict", "Dict", "list", "List"):
            return True
    return False


def _has_field_kwarg(value: ast.AST | None, kwarg: str, func_name: str = "Field") -> bool:
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if not (isinstance(func, ast.Name) and func.id == func_name):
        return False
    return any(kw.arg == kwarg for kw in value.keywords)


def _has_field_max_length(value: ast.AST | None, func_name: str = "Field") -> bool:
    return _has_field_kwarg(value, "max_length", func_name)


def _has_field_allow_inf_nan_false(value: ast.AST | None) -> bool:
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if not (isinstance(func, ast.Name) and func.id == "Field"):
        return False
    return any(
        kw.arg == "allow_inf_nan" and isinstance(kw.value, ast.Constant) and kw.value.value is False
        for kw in value.keywords
    )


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


def _iter_same_scope_calls(fn_node: ast.AST):
    """Yield ast.Call nodes directly within fn_node, without descending into nested functions."""
    stack = list(ast.iter_child_nodes(fn_node))
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(cur, ast.Call):
            yield cur
        stack.extend(ast.iter_child_nodes(cur))


def check_file(path: Path) -> list[str]:  # noqa: C901, PLR0912, PLR0915
    rel = _rel(path)
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    findings: list[str] = []

    router_prefixes: dict[str, str] = {}
    for top_node in tree.body:
        if isinstance(top_node, ast.Assign) and len(top_node.targets) == 1 and isinstance(top_node.targets[0], ast.Name):
            if isinstance(top_node.value, ast.Call) and _call_name(top_node.value) == "APIRouter":
                for kw in top_node.value.keywords:
                    if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        router_prefixes[top_node.targets[0].id] = kw.value.value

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
                    f"{rel}:{node.lineno}: raw urllib.request.urlopen() outside allowlist; use http_client.public_urlopen()"
                )
            if cname.endswith("vendor_urlopen") and rel not in VENDOR_HOST_ALLOWLIST and rel != "http_client.py":
                findings.append(
                    f"{rel}:{node.lineno}: vendor_urlopen() outside allowlist; use http_client.public_urlopen()"
                )

            # 6b. Raw storage client outside storage.py
            if cname == "get_raw_storage_client" and rel != "storage.py":
                findings.append(
                    f"{rel}:{node.lineno}: get_raw_storage_client() outside storage.py; use get_storage_client() (TenantStorage)"
                )

            # 7. Dangerous primitives
            if cname in ("eval", "exec", "pickle.loads", "pickle.load", "os.system", "os.popen", "marshal.loads"):
                findings.append(f"{rel}:{node.lineno}: dangerous call {cname}() is forbidden")
            if cname == "yaml.load" and not any(
                kw.arg == "Loader" and isinstance(kw.value, ast.Attribute) and kw.value.attr == "SafeLoader"
                for kw in node.keywords
            ):
                findings.append(f"{rel}:{node.lineno}: unsafe yaml.load() without SafeLoader is forbidden")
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
                    for k, v in zip(headers_node.keys, headers_node.values):  # noqa: B905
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

    # 5, 11, 16, 17. Unbounded Pydantic BaseModel fields across all backend modules
    pydantic_classes: set[str] = {"BaseModel"}
    changed = True
    while changed:
        changed = False
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name not in pydantic_classes:
                base_names = {
                    (b.id if isinstance(b, ast.Name) else b.attr if isinstance(b, ast.Attribute) else "")
                    for b in node.bases
                }
                if base_names & pydantic_classes:
                    pydantic_classes.add(node.name)
                    changed = True

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name in pydantic_classes:
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    if _is_str_annotation(stmt.annotation) and not _has_field_max_length(stmt.value):
                        findings.append(
                            f"{rel}:{stmt.lineno}: {node.name}.{stmt.target.id} is an unbounded str field; add Field(..., max_length=...)"
                        )
                    elif _is_unbounded_list_str_annotation(stmt.annotation):
                        findings.append(
                            f"{rel}:{stmt.lineno}: {node.name}.{stmt.target.id} uses unbounded list[str]; use list[Annotated[str, Field(max_length=...)]]"
                        )
                    elif _is_complex_collection_annotation(stmt.annotation) and not _has_field_max_length(stmt.value):
                        findings.append(
                            f"{rel}:{stmt.lineno}: {node.name}.{stmt.target.id} is an unbounded dict/list field; add Field(..., max_length=...)"
                        )
                    elif _is_float_annotation(stmt.annotation) and not _has_field_allow_inf_nan_false(stmt.value):
                        findings.append(
                            f"{rel}:{stmt.lineno}: {node.name}.{stmt.target.id} is a float field missing allow_inf_nan=False; add Field(..., allow_inf_nan=False)"
                        )

    # 8. Unbounded Form(...) string parameters across all route handlers (positional, kwonly, Annotated)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pairs: list[tuple[ast.arg, ast.AST | None]] = []
            args = node.args.args
            defaults = node.args.defaults
            offset = len(args) - len(defaults)
            for idx, default in enumerate(defaults):
                pairs.append((args[offset + idx], default))
            for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults):  # noqa: B905
                pairs.append((arg, default))
            for arg, default in pairs:
                if isinstance(default, ast.Call) and _call_name(default) == "Form":
                    if _is_str_annotation(arg.annotation) and not _has_field_max_length(default, "Form"):
                        findings.append(
                            f"{rel}:{arg.lineno}: {node.name}({arg.arg}) uses unbounded Form(...) string; add max_length=..."
                        )
                ann = arg.annotation
                if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Annotated":
                    if isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) >= 2:
                        base_ann = ann.slice.elts[0]
                        for meta in ann.slice.elts[1:]:
                            if isinstance(meta, ast.Call) and _call_name(meta) == "Form":
                                if _is_str_annotation(base_ann) and not _has_field_max_length(meta, "Form"):
                                    findings.append(
                                        f"{rel}:{arg.lineno}: {node.name}({arg.arg}) uses unbounded Annotated Form(...) string; add max_length=..."
                                    )

            # 18. Unbounded str query parameters on /public route handlers
            public_paths: list[str] = []
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                    if dec.func.attr in ("get", "post", "put", "patch", "delete"):
                        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                            rname = dec.func.value.id if isinstance(dec.func.value, ast.Name) else ""
                            full_path = router_prefixes.get(rname, "") + dec.args[0].value
                            if "/public" in full_path:
                                public_paths.append(full_path)
            if public_paths:
                path_params = set()
                for p in public_paths:
                    path_params.update(re.findall(r"\{([^}:]+)", p))
                all_param_pairs: list[tuple[ast.arg, ast.AST | None]] = []
                p_args = node.args.args
                p_defs = node.args.defaults
                p_off = len(p_args) - len(p_defs)
                for i, a in enumerate(p_args):
                    d = p_defs[i - p_off] if i >= p_off else None
                    all_param_pairs.append((a, d))
                for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults):  # noqa: B905
                    all_param_pairs.append((a, d))
                for a, d in all_param_pairs:
                    if a.arg in path_params:
                        continue
                    if not _is_str_annotation(a.annotation):
                        continue
                    if isinstance(d, ast.Call) and _call_name(d) in ("Depends", "Form", "Body", "Header", "Cookie", "File", "Path"):
                        continue
                    if isinstance(d, ast.Call) and _call_name(d) == "Query":
                        if not _has_field_max_length(d, "Query"):
                            findings.append(
                                f"{rel}:{a.lineno}: public route {node.name}({a.arg}) uses Query(...) without max_length=..."
                            )
                    else:
                        findings.append(
                            f"{rel}:{a.lineno}: public route {node.name}({a.arg}) uses unbounded str query parameter; add Query(..., max_length=...)"
                        )

    # 12. Blocking PDF/OCR/subprocess/DB/storage/SMTP calls directly inside async def handlers
    _BLOCKING_ASYNC_CALLS = {
        "remediate_pdf_bytes",
        "pdf_to_accessible_html",
        "extract_pdf_document",
        "subprocess.run",
        "pool.connection",
        "raw_connection",
        "_storage",
        "staged_object",
        "send_direct_email",
        "tenancy.resolve_tenant_for_request",
        "resolve_tenant_for_request",
        "observability.send_error_alert",
        "send_error_alert",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef):
            for sub in _iter_same_scope_calls(node):
                if _call_name(sub) in _BLOCKING_ASYNC_CALLS:
                    findings.append(
                        f"{rel}:{sub.lineno}: blocking call {_call_name(sub)}() inside async def {node.name}(); offload via run_in_threadpool()"
                    )

    # 12b. Object-storage I/O or SMTP calls nested inside an open pool.connection() block
    _IN_POOL_FORBIDDEN_CALLS = {"staged_object", "send_direct_email", "_remove_storage_objects"}
    for node in ast.walk(tree):
        if isinstance(node, ast.With) and any(
            isinstance(item.context_expr, ast.Call)
            and _call_name(item.context_expr) in ("pool.connection", "raw_connection")
            for item in node.items
        ):
            for sub in _iter_same_scope_calls(node):
                cname = _call_name(sub)
                # With conn=, send_direct_email only saves the message in that transaction; nothing leaves yet.
                if cname == "send_direct_email" and any(k.arg == "conn" for k in sub.keywords):
                    continue
                if cname in _IN_POOL_FORBIDDEN_CALLS or (
                    isinstance(sub.func, ast.Attribute) and sub.func.attr in ("copy_object", "remove_object")
                ):
                    findings.append(
                        f"{rel}:{sub.lineno}: {cname or sub.func.attr}() inside with pool.connection(); move I/O outside DB checkout"
                    )

    # 9. Unbounded iteration over HTTP/SSE response objects (`for ... in resp:`)
    for node in ast.walk(tree):
        if isinstance(node, ast.With):
            urlopen_vars: set[str] = set()
            for item in node.items:
                if isinstance(item.context_expr, ast.Call):
                    cname = _call_name(item.context_expr)
                    if cname in (
                        "urllib.request.urlopen", "ssrf_safe_urlopen", "external_search.ssrf_safe_urlopen",
                        "http_client.vendor_urlopen", "http_client.public_urlopen",
                    ) and isinstance(item.optional_vars, ast.Name):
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

    # 20. Raw .put_object() calls outside storage.py, backup/, and explicit non-transactional allowlist
    _PUT_OBJECT_ALLOWLIST = {
        ("agendas/packets_and_comments.py", "_get_or_render_packet_bytes"),
        ("agendas/packets_and_comments.py", "_get_or_render_minutes_bytes"),
        ("agendas/item_documents.py", "update_document"),
        ("codification/routes.py", "upload_section_image"),
    }
    if rel != "storage.py" and not rel.startswith("backup/"):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if (rel, node.name) in _PUT_OBJECT_ALLOWLIST:
                    continue
                for sub in _iter_same_scope_calls(node):
                    if isinstance(sub.func, ast.Attribute) and sub.func.attr == "put_object":
                        findings.append(
                            f"{rel}:{sub.lineno}: raw .put_object() in {node.name}(); use staged_object() from app.storage"
                        )

    # 21. Legacy _EMAIL_RE regexes
    if re.search(r"(?<![A-Z0-9_])_EMAIL_RE\b", src):
        findings.append(
            f"{rel}: legacy _EMAIL_RE found; use canonical EmailStr / validate_optional_email from app.models"
        )

    # 22. Depends(require_not_demo_mode) leaks `action` query param into OpenAPI
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node) == "Depends" and node.args:
            arg0 = node.args[0]
            if isinstance(arg0, ast.Name) and arg0.id == "require_not_demo_mode":
                findings.append(
                    f"{rel}:{node.lineno}: Depends(require_not_demo_mode) is forbidden; call require_not_demo_mode() directly or use middleware"
                )
            elif isinstance(arg0, ast.Call) and _call_name(arg0) == "require_not_demo_mode":
                findings.append(
                    f"{rel}:{node.lineno}: Depends(require_not_demo_mode(...)) is forbidden; call require_not_demo_mode() directly"
                )

    # 26. Admin/infra/staff mutating endpoints & all DELETE endpoints must emit record_audit(...) or # audit-exempt:
    _AUDIT_REQUIRED_FILES = {
        "users.py",
        "integrations.py",
        "webhooks.py",
        "updates.py",
        "registry.py",
        "backup/archive.py",
        "backup/offsite_and_demo.py",
        "backup/storage_admin.py",
    }
    _AUDIT_ALLOWLIST = {
        ("integrations.py", "validate_google_cloud_key"),
        ("integrations.py", "test_email_config"),
    }
    _STAFF_AUTH_RE = re.compile(
        r"\b(?:require_admin|require_infra_admin|require_staff|_require_ai_user|_require_billing_staff|_require_utilities_staff)\b"
        r"|require_permission\((?![\s'\"]*(?:permits|complaints)\.submit['\"\s]*\))"
    )
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decs = [ast.unparse(d) for d in node.decorator_list]
            is_del = any(".delete(" in d for d in decs)
            is_post_patch = any(m in d for d in decs for m in (".post(", ".patch(", ".put("))
            is_any_mut = is_del or is_post_patch
            if not is_any_mut:
                continue
            if (rel, node.name) in _AUDIT_ALLOWLIST:
                continue
            fsrc = ast.get_source_segment(src, node) or ""
            must_audit = (
                rel in _AUDIT_REQUIRED_FILES
                or is_del
                or (is_post_patch and bool(_STAFF_AUTH_RE.search(fsrc)))
            )
            if must_audit and "record_audit(" not in fsrc and "# audit-exempt:" not in fsrc:
                findings.append(
                    f"{rel}:{node.lineno}: mutating route {node.name}() must call record_audit() or declare # audit-exempt: <reason>"
                )

    # 28. Unbounded threading.Thread spawning (must use bounded ThreadPoolExecutor)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node) == "threading.Thread":
            findings.append(
                f"{rel}:{node.lineno}: raw threading.Thread() found; use a bounded ThreadPoolExecutor"
            )

    return findings


_RAW_HTTP_TEST_RE = re.compile(r"/\^https\?:\\/\\//i\.test\(")
_INLINE_SLASH_URL_RE = re.compile(r"startsWith\(\s*['\"]/['\"]\s*\)\s*&&\s*![^&]*startsWith\(\s*['\"]//['\"]\s*\)")
_DANGEROUS_DOM_RE = re.compile(
    r"\bdangerouslySetInnerHTML\b|\.(?:inner|outer)HTML\s*=|\binsertAdjacentHTML\s*\(|\bdocument\.write\s*\(|\beval\s*\(|\bnew\s+Function\s*\("
)
_LOC_HREF_ASSIGN_RE = re.compile(r"\b(?:window\.)?location\.href\s*=\s*([^;\n]+)")
_LOC_CALL_RE = re.compile(r"\b(?:window\.)?location\.(?:replace|assign)\s*\(\s*([^)\n]+)\)")
_SAFE_LOC_RHS_RE = re.compile(r"^(?:['\"`]/|safeHttpUrl\s*\(|safe[A-Za-z0-9_]*\b|candidate\.includes\b|dest\b)")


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
        if not rel.endswith("RichTextContent.jsx") and _INLINE_SLASH_URL_RE.search(line):
            findings.append(
                f"{rel}:{lineno}: inline startsWith('/') URL check; use safeHttpUrl() from safeUrl.js"
            )
        if _DANGEROUS_DOM_RE.search(line):
            findings.append(
                f"{rel}:{lineno}: dangerous DOM/eval sink found; avoid raw HTML/eval execution"
            )
        m_loc = _LOC_HREF_ASSIGN_RE.search(line)
        if m_loc:
            rhs = m_loc.group(1).strip()
            if not _SAFE_LOC_RHS_RE.match(rhs):
                findings.append(
                    f"{rel}:{lineno}: unvalidated location.href assignment ({rhs}); validate via safeHttpUrl() first"
                )
        m_call = _LOC_CALL_RE.search(line)
        if m_call:
            arg = m_call.group(1).strip()
            if not _SAFE_LOC_RHS_RE.match(arg) and not (rel.endswith("home.jsx") and arg.startswith("raw.includes(")):
                findings.append(
                    f"{rel}:{lineno}: unvalidated location.replace/assign ({arg}); validate via safeHttpUrl() or use a static '/' path"
                )
    return findings


def check_rate_limit_configs() -> list[str]:
    findings: list[str] = []
    rl_path = API_APP / "rate_limit.py"
    if rl_path.is_file():
        rl_src = rl_path.read_text(encoding="utf-8")
        if '"/api/change-password"' not in rl_src:
            findings.append("api/app/rate_limit.py: missing rate-limit rule for POST /api/change-password")
    rate_limits_path = ROOT / "web" / "nginx_rate_limits.conf"
    rate_limits_src = rate_limits_path.read_text(encoding="utf-8") if rate_limits_path.is_file() else ""
    for cfg_rel in ("web/nginx.conf", "web/nginx.demo.conf"):
        cfg_path = ROOT / cfg_rel
        if not cfg_path.is_file():
            continue
        cfg_src = cfg_path.read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in cfg_src and rate_limits_src:
            cfg_src = cfg_src.replace("include /etc/nginx/nginx_rate_limits.conf;", rate_limits_src)
        if "change-password" not in cfg_src:
            findings.append(f"{cfg_rel}: missing rate-limit coverage for /api/change-password")
        if "records/public/files/[0-9]+/download" not in cfg_src:
            findings.append(f"{cfg_rel}: missing rate-limit coverage for /api/records/public/files/{{id}}/download")
        if "agendas/public/[0-9]+/(packet|minutes)\\.pdf" not in cfg_src or "zone=heavy_pdf" not in cfg_src:
            findings.append(f"{cfg_rel}: missing heavy_pdf rate-limit coverage for /api/agendas/public/{{id}}/(packet|minutes).pdf")
        if "location = /api/ai/public/command/stream" not in cfg_src or "proxy_buffering off;" not in cfg_src:
            findings.append(f"{cfg_rel}: missing dedicated unbuffered SSE location = /api/ai/public/command/stream")
    return findings


def check_structural_invariants() -> list[str]:  # noqa: C901, PLR0912
    findings: list[str] = []

    main_path = API_APP / "main.py"
    if main_path.is_file():
        main_src = main_path.read_text(encoding="utf-8")
        if 'app.middleware("http")(demo_mode_infra_guard_middleware)' not in main_src:
            findings.append("api/app/main.py: missing demo_mode_infra_guard_middleware")
        if "def _run_daily_jobs_for_all_tenants" in main_src:
            idx = main_src.index("def _run_daily_jobs_for_all_tenants")
            snippet = main_src[idx : idx + 200]
            if "is_demo_mode()" not in snippet:
                findings.append("api/app/main.py: _run_daily_jobs_for_all_tenants must short-circuit on is_demo_mode()")

    th_path = API_APP / "ai_assistant" / "tool_helpers.py"
    if th_path.is_file():
        th_src = th_path.read_text(encoding="utf-8")
        if "_DEMO_BLOCKED_TOOLS" not in th_src or "if is_demo_mode() and name in _DEMO_BLOCKED_TOOLS:" not in th_src:
            findings.append("api/app/ai_assistant/tool_helpers.py: _check_tool_access must enforce _DEMO_BLOCKED_TOOLS")

    ai_routes_path = API_APP / "ai_assistant" / "routes.py"
    if ai_routes_path.is_file():
        ai_src = ai_routes_path.read_text(encoding="utf-8")
        if "if not public_mode:" not in ai_src:
            findings.append("api/app/ai_assistant/routes.py: _run_ai_command must guard record_audit with `if not public_mode:`")

    # 25. Scheduled/background jobs must check is_demo_mode() (and is_module_enabled() when module-scoped)
    _JOB_CHECKS = (
        ("payments/late_fees.py", "run_daily_late_fees_and_delinquency", True, True),
        ("permits/compliance.py", "run_daily_compliance_digest", True, True),
        ("permits/fees_and_renewals.py", "run_recurring_renewals", True, True),
        ("notices.py", "run_scheduled_publishing", True, True),
        ("agendas/routes.py", "run_scheduled_publishing", True, True),
        ("sla.py", "run_sla_escalation_digest", True, True),
        ("backup/offsite_and_demo.py", "run_scheduled_offsite_backup", True, False),
        ("backup/offsite_and_demo.py", "run_retention_policies", True, False),
    )
    for rel_path, fn_name, req_demo, req_mod in _JOB_CHECKS:
        fpath = API_APP / rel_path
        if not fpath.is_file():
            continue
        fsrc = fpath.read_text(encoding="utf-8")
        ftree = ast.parse(fsrc)
        fn_node = next(
            (n for n in ast.walk(ftree) if isinstance(n, ast.FunctionDef) and n.name == fn_name),
            None,
        )
        if fn_node is None:
            findings.append(f"api/app/{rel_path}: missing scheduled job {fn_name}()")
            continue
        fn_seg = ast.get_source_segment(fsrc, fn_node) or ""
        if req_demo and "is_demo_mode()" not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must check is_demo_mode()")
        if req_mod and "is_module_enabled(" not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must check is_module_enabled()")

    # 27. Row-locking invariants on critical payment & user mutations
    _ROW_LOCK_CHECKS = (
        ("payments/stripe_routes.py", "_settle_checkout_session"),
        ("payments/late_fees.py", "_apply_late_fees_impl"),
        ("payments/bills.py", "delete_bill"),
        ("users.py", "update_user"),
        ("users.py", "delete_user"),
    )
    for rel_path, fn_name in _ROW_LOCK_CHECKS:
        fpath = API_APP / rel_path
        if not fpath.is_file():
            continue
        fsrc = fpath.read_text(encoding="utf-8")
        ftree = ast.parse(fsrc)
        fn_node = next(
            (n for n in ast.walk(ftree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn_name),
            None,
        )
        if fn_node is None:
            continue
        fn_seg = ast.get_source_segment(fsrc, fn_node) or ""
        if "FOR UPDATE" not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must use row-level FOR UPDATE locking")

    return findings


def main() -> int:
    all_findings: list[str] = []
    for path in sorted(API_APP.rglob("*.py")):
        all_findings.extend(check_file(path))
    if WEB_SRC.is_dir():
        for ext in ("*.js", "*.jsx"):
            for path in sorted(WEB_SRC.rglob(ext)):
                all_findings.extend(check_frontend_file(path))
    all_findings.extend(check_rate_limit_configs())
    all_findings.extend(check_structural_invariants())

    if all_findings:
        print("Security guard check FAILED with the following findings:", file=sys.stderr)
        for item in all_findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print("Security guard check PASSED (0 findings).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
