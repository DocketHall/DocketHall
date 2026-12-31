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
  7. (Removed: Ruff's S102, S301, S302, S307, S506, S602, S604 and S605 cover eval, exec,
     pickle, marshal, unsafe yaml.load and shell=True.)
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
 21. Legacy `_EMAIL_RE` regexes in `api/app/` (must use `Email` in bounded_types.py / `validate_optional_email`).
 22. `Depends(require_not_demo_mode)` dependency usage (must call `require_not_demo_mode()` or use middleware).
 23. Structural Demo-Mode invariants in `main.py`.
 24. Public AI command audit-log suppression (`if not public_mode: record_audit(...)`).
 25. Scheduled/background job `is_demo_mode` & `is_module_enabled` invariants.
 26. Admin/infra mutating endpoints must emit `record_audit(...)`.
 27. Row-locking (`FOR UPDATE` / `SKIP LOCKED`) invariants on critical payment & user mutations.
 28. Unbounded `threading.Thread(...)` spawning in `api/app/` (must use bounded `ThreadPoolExecutor`).
 29. SQL whose text is not fixed in the source code (`sql_text.py`).
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from sql_text import SQL_TEXT_ALLOWLIST, Parsed, check_sql_text

ROOT = Path(__file__).resolve().parent.parent
API_APP = ROOT / "api" / "app"
WEB_SRC = ROOT / "web" / "src"

BOUNDED_TYPE_NAMES = {
    "ShortStr",
    "NameStr",
    "TitleStr",
    "UrlStr",
    "Email",
    "Phone",
    "ListedPhone",
    "TextStr",
    "LongTextStr",
    "BoundedStrList",
    "BoundedUrlList",
}

# The only modules that may call urllib.request.urlopen: the shared client and the SSRF wrapper.
URLOPEN_ALLOWLIST = {
    "other_sites/external_search.py",
    "other_sites/http_client.py",
}

# Modules allowed to open a request without the SSRF checks, because the host is a fixed vendor.
VENDOR_HOST_ALLOWLIST = {
    "ai_assistant/providers.py",
    "integrations/google_cloud.py",
    "payments/stripe_api.py",
    "sign_in/sso_oidc.py",
    "setup/updates.py",
}

# Backup routes requiring infra-admin authorization and/or demo-mode guard.
BACKUP_INFRA_ROUTES = {
    "backup/archive.py": {"export_archive", "import_archive"},
    "backup/offsite.py": {
        "get_backup_policy",
        "download_offsite_snapshot",
        "update_backup_policy",
        "trigger_offsite_backup",
    },
}

BACKUP_NO_DEMO_ROUTES = {
    "backup/archive.py": {"update_backup_settings", "export_archive", "import_archive"},
    "backup/offsite.py": {
        "update_backup_policy",
        "trigger_offsite_backup",
        "trigger_retention_policies",
    },
    "backup/demo.py": {"seed_demo_city_data"},
}


# RequiredText says that something must be there, not how long it may be.
_UNLIMITED_TEXT = {"str", "RequiredText"}


def _rel(path: Path) -> str:
    return path.relative_to(API_APP).as_posix()


def _is_str_annotation(ann: ast.AST | None) -> bool:
    """Return True if annotation is `str` or `str | None` / `Optional[str]`."""
    if ann is None:
        return False
    if isinstance(ann, ast.Name):
        if ann.id in BOUNDED_TYPE_NAMES:
            return False
        return ann.id in _UNLIMITED_TEXT
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        sides = [ann.left, ann.right]
        has_str = any(isinstance(s, ast.Name) and s.id in _UNLIMITED_TEXT for s in sides)
        has_none = any(isinstance(s, ast.Constant) and s.value is None for s in sides)
        return has_str and has_none
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Optional":
        return isinstance(ann.slice, ast.Name) and ann.slice.id in _UNLIMITED_TEXT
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


class Source(NamedTuple):
    """One parsed backend module, as the per-file rules see it."""

    rel: str
    text: str
    tree: ast.Module


def functions(tree: ast.AST) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    return (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))


def _calls(tree: ast.AST) -> Iterator[ast.Call]:
    return (n for n in ast.walk(tree) if isinstance(n, ast.Call))


def _segment(source: Source, node: ast.AST) -> str:
    return ast.get_source_segment(source.text, node) or ""


# 1. Backup route auth & demo-mode guards
def check_backup_route_guards(source: Source) -> list[str]:
    findings: list[str] = []
    infra_funcs = BACKUP_INFRA_ROUTES.get(source.rel, set())
    no_demo_funcs = BACKUP_NO_DEMO_ROUTES.get(source.rel, set())
    for node in functions(source.tree):
        if node.name in infra_funcs and "Depends(require_infra_admin)" not in _segment(source, node):
            findings.append(f"{source.rel}:{node.lineno}: {node.name} must require Depends(require_infra_admin)")
        if node.name in no_demo_funcs and "require_not_demo_mode(" not in _segment(source, node):
            findings.append(f"{source.rel}:{node.lineno}: {node.name} must call require_not_demo_mode(...)")
    return findings


# 3. Weak URL validators
def check_weak_url_validators(source: Source) -> list[str]:
    findings: list[str] = []
    for node in functions(source.tree):
        name = node.name.lower()
        if "url" not in name or not any(tok in name for tok in ("clean", "valid", "check", "safe")):
            continue
        fn_src = _segment(source, node)
        if 'startswith("http://' not in fn_src and "startswith('http://" not in fn_src:
            continue
        if any(tok in fn_src for tok in ("urlparse(", "validate_public_url", "_validate_and_resolve_public_url")):
            continue
        # Relative-path quick links that allow `/` plus http(s) are okay if they check control chars
        if 'val.startswith("/")' not in fn_src:
            findings.append(
                f"{source.rel}:{node.lineno}: {node.name} uses weak startswith('http') URL check without urlparse()"
            )
    return findings


# 6. Raw urllib.request.urlopen outside allowlist
def check_raw_urlopen(source: Source) -> list[str]:
    if source.rel in URLOPEN_ALLOWLIST:
        return []
    return [
        f"{source.rel}:{node.lineno}: raw urllib.request.urlopen() outside allowlist; use http_client.public_urlopen()"
        for node in _calls(source.tree)
        if _call_name(node) == "urllib.request.urlopen"
    ]


# 6a. A request without the SSRF checks outside the fixed-vendor modules
def check_vendor_urlopen(source: Source) -> list[str]:
    if source.rel in VENDOR_HOST_ALLOWLIST or source.rel == "other_sites/http_client.py":
        return []
    return [
        f"{source.rel}:{node.lineno}: vendor_urlopen() outside allowlist; use http_client.public_urlopen()"
        for node in _calls(source.tree)
        if _call_name(node).endswith("vendor_urlopen")
    ]


# 6b. Raw storage client outside storage/
def check_raw_storage_client(source: Source) -> list[str]:
    if source.rel.startswith("storage/"):
        return []
    return [
        f"{source.rel}:{node.lineno}: get_raw_storage_client() outside storage/; use get_storage_client() (TenantStorage)"
        for node in _calls(source.tree)
        if _call_name(node) == "get_raw_storage_client"
    ]


def _response_headers(source: Source) -> Iterator[tuple[ast.Call, str | None, dict[str, ast.AST]]]:
    """Each Response-like call with a literal headers dict: (call, media type, lower-cased headers)."""
    for node in _calls(source.tree):
        if _call_name(node) not in ("Response", "StreamingResponse", "FileResponse"):
            continue
        media_type = None
        headers_node = None
        for kw in node.keywords:
            if kw.arg == "media_type" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                media_type = kw.value.value.lower()
            elif kw.arg == "headers":
                headers_node = kw.value
        if isinstance(headers_node, ast.Dict):
            headers = {
                k.value.lower(): v
                for k, v in zip(headers_node.keys, headers_node.values)  # noqa: B905
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
            }
            yield node, media_type, headers


# 2a. PDF/ZIP responses carry nosniff
def check_download_nosniff(source: Source) -> list[str]:
    return [
        f"{source.rel}:{node.lineno}: {_call_name(node)}(media_type={media_type!r}) missing X-Content-Type-Options: nosniff"
        for node, media_type, headers in _response_headers(source)
        if media_type in ("application/pdf", "application/zip") and "x-content-type-options" not in headers
    ]


# 2b. Content-Disposition raw subscript interpolation
def check_content_disposition(source: Source) -> list[str]:
    findings: list[str] = []
    for node, _media_type, headers in _response_headers(source):
        value = headers.get("content-disposition")
        if not isinstance(value, ast.JoinedStr):
            continue
        findings.extend(
            f"{source.rel}:{node.lineno}: Content-Disposition interpolates raw subscript without sanitization"
            for part in value.values
            if isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Subscript)
        )
    return findings


# 4. Naive email-list splitting (`"@" in` inside list comprehension over split)
def check_email_list_splitting(source: Source) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(source.tree):
        if not isinstance(node, ast.ListComp):
            continue
        comp_src = _segment(source, node)
        if ('"@" in' in comp_src or "'@' in" in comp_src) and ("re.split(" in comp_src or ".split(" in comp_src):
            findings.append(
                f"{source.rel}:{node.lineno}: naive email-list splitting using '@' check; use strict email validator"
            )
    return findings


def model_fields(source: Source) -> Iterator[tuple[str, int, ast.AnnAssign]]:
    """(class.field, line, statement) for each field of a BaseModel, or of a subclass in the same file."""
    pydantic_classes: set[str] = {"BaseModel"}
    changed = True
    while changed:
        changed = False
        for node in source.tree.body:
            if isinstance(node, ast.ClassDef) and node.name not in pydantic_classes:
                base_names = {
                    (b.id if isinstance(b, ast.Name) else b.attr if isinstance(b, ast.Attribute) else "")
                    for b in node.bases
                }
                if base_names & pydantic_classes:
                    pydantic_classes.add(node.name)
                    changed = True

    for node in source.tree.body:
        if isinstance(node, ast.ClassDef) and node.name in pydantic_classes:
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    yield f"{node.name}.{stmt.target.id}", stmt.lineno, stmt


# 5. Unbounded str model fields
def check_model_str_fields(source: Source) -> list[str]:
    return [
        f"{source.rel}:{line}: {field} is an unbounded str field; add Field(..., max_length=...)"
        for field, line, stmt in model_fields(source)
        if _is_str_annotation(stmt.annotation) and not _has_field_max_length(stmt.value)
    ]


# 11. Unbounded list[str] elements
def check_model_str_lists(source: Source) -> list[str]:
    return [
        f"{source.rel}:{line}: {field} uses unbounded list[str]; use list[Annotated[str, Field(max_length=...)]]"
        for field, line, stmt in model_fields(source)
        if _is_unbounded_list_str_annotation(stmt.annotation)
    ]


# 16. Unbounded dict/list fields (list[str] is rule 11's)
def check_model_collections(source: Source) -> list[str]:
    return [
        f"{source.rel}:{line}: {field} is an unbounded dict/list field; add Field(..., max_length=...)"
        for field, line, stmt in model_fields(source)
        if _is_complex_collection_annotation(stmt.annotation)
        and not _is_unbounded_list_str_annotation(stmt.annotation)
        and not _has_field_max_length(stmt.value)
    ]


# 17. float fields that accept NaN and infinity
def check_model_floats(source: Source) -> list[str]:
    return [
        f"{source.rel}:{line}: {field} is a float field missing allow_inf_nan=False; add Field(..., allow_inf_nan=False)"
        for field, line, stmt in model_fields(source)
        if _is_float_annotation(stmt.annotation) and not _has_field_allow_inf_nan_false(stmt.value)
    ]


def parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[tuple[ast.arg, ast.AST | None]]:
    """Positional and keyword-only parameters with their defaults (None when there is none)."""
    args = node.args.args
    defaults = node.args.defaults
    offset = len(args) - len(defaults)
    pairs: list[tuple[ast.arg, ast.AST | None]] = [
        (arg, defaults[i - offset] if i >= offset else None) for i, arg in enumerate(args)
    ]
    pairs.extend(zip(node.args.kwonlyargs, node.args.kw_defaults))  # noqa: B905
    return pairs


def _annotated_form_is_unbounded(ann: ast.AST | None) -> bool:
    if not (isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Annotated"):
        return False
    if not (isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) >= 2):
        return False
    base_ann = ann.slice.elts[0]
    return _is_str_annotation(base_ann) and any(
        isinstance(meta, ast.Call) and _call_name(meta) == "Form" and not _has_field_max_length(meta, "Form")
        for meta in ann.slice.elts[1:]
    )


# 8. Unbounded Form(...) string parameters (positional, kwonly, Annotated)
def check_form_strings(source: Source) -> list[str]:
    findings: list[str] = []
    for node in functions(source.tree):
        for arg, default in parameters(node):
            if isinstance(default, ast.Call) and _call_name(default) == "Form":
                if _is_str_annotation(arg.annotation) and not _has_field_max_length(default, "Form"):
                    findings.append(
                        f"{source.rel}:{arg.lineno}: {node.name}({arg.arg}) uses unbounded Form(...) string; add max_length=..."
                    )
            if _annotated_form_is_unbounded(arg.annotation):
                findings.append(
                    f"{source.rel}:{arg.lineno}: {node.name}({arg.arg}) uses unbounded Annotated Form(...) string; add max_length=..."
                )
    return findings


def _router_prefixes(tree: ast.Module) -> dict[str, str]:
    prefixes: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, ast.Call) and _call_name(node.value) == "APIRouter":
                for kw in node.value.keywords:
                    if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        prefixes[node.targets[0].id] = kw.value.value
    return prefixes


def _public_paths(node: ast.FunctionDef | ast.AsyncFunctionDef, prefixes: dict[str, str]) -> list[str]:
    paths: list[str] = []
    for dec in node.decorator_list:
        if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
            continue
        if dec.func.attr not in ("get", "post", "put", "patch", "delete"):
            continue
        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
            router = dec.func.value.id if isinstance(dec.func.value, ast.Name) else ""
            full_path = prefixes.get(router, "") + dec.args[0].value
            if "/public" in full_path:
                paths.append(full_path)
    return paths


# 18. Unbounded str query parameters on /public route handlers
def check_public_query_strings(source: Source) -> list[str]:
    findings: list[str] = []
    prefixes = _router_prefixes(source.tree)
    for node in functions(source.tree):
        public_paths = _public_paths(node, prefixes)
        if not public_paths:
            continue
        path_params = {name for p in public_paths for name in re.findall(r"\{([^}:]+)", p)}
        for a, d in parameters(node):
            if a.arg in path_params or not _is_str_annotation(a.annotation):
                continue
            default = _call_name(d) if isinstance(d, ast.Call) else ""
            if default in ("Depends", "Form", "Body", "Header", "Cookie", "File", "Path"):
                continue
            if default != "Query":
                findings.append(
                    f"{source.rel}:{a.lineno}: public route {node.name}({a.arg}) uses unbounded str query parameter; add Query(..., max_length=...)"
                )
            elif not _has_field_max_length(d, "Query"):
                findings.append(
                    f"{source.rel}:{a.lineno}: public route {node.name}({a.arg}) uses Query(...) without max_length=..."
                )
    return findings


# 12. Blocking PDF/OCR/subprocess/DB/storage/SMTP calls directly inside async def handlers
_BLOCKING_ASYNC_CALLS = {
    "remediate_pdf_bytes",
    "pdf_to_accessible_html",
    "extract_pdf_document",
    "subprocess.run",
    "pool.connection",
    "raw_connection",
    "document_storage",
    "staged_object",
    "send_direct_email",
    "tenancy.resolve_tenant_for_request",
    "resolve_tenant_for_request",
    "observability.send_error_alert",
    "send_error_alert",
}


def check_blocking_async_calls(source: Source) -> list[str]:
    return [
        f"{source.rel}:{sub.lineno}: blocking call {_call_name(sub)}() inside async def {node.name}(); offload via run_in_threadpool()"
        for node in ast.walk(source.tree)
        if isinstance(node, ast.AsyncFunctionDef)
        for sub in _iter_same_scope_calls(node)
        if _call_name(sub) in _BLOCKING_ASYNC_CALLS
    ]


# 12b. Object-storage I/O or SMTP calls nested inside an open pool.connection() block
_IN_POOL_FORBIDDEN_CALLS = {"staged_object", "send_direct_email", "remove_storage_objects"}


def _calls_inside_checkout(node: ast.With) -> Iterator[ast.Call]:
    """The calls made while the block holds a pooled connection, none when it takes no connection.

    Items listed ahead of the connection in the same `with` are entered first and left last, so they are outside it.
    """
    for index, item in enumerate(node.items):
        if isinstance(item.context_expr, ast.Call) and _call_name(item.context_expr) in ("pool.connection", "raw_connection"):
            yield from _iter_same_scope_calls(ast.With(items=node.items[index:], body=node.body))
            return


def check_io_inside_db_checkout(source: Source) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(source.tree):
        if not isinstance(node, ast.With):
            continue
        for sub in _calls_inside_checkout(node):
            cname = _call_name(sub)
            # With conn=, send_direct_email only saves the message in that transaction; nothing leaves yet.
            if cname == "send_direct_email" and any(k.arg == "conn" for k in sub.keywords):
                continue
            attr = sub.func.attr if isinstance(sub.func, ast.Attribute) else ""
            if cname in _IN_POOL_FORBIDDEN_CALLS or attr in ("copy_object", "remove_object"):
                findings.append(
                    f"{source.rel}:{sub.lineno}: {cname or attr}() inside with pool.connection(); move I/O outside DB checkout"
                )
    return findings


# 9. Unbounded iteration over HTTP/SSE response objects (`for ... in resp:`)
_OPENERS = (
    "urllib.request.urlopen", "ssrf_safe_urlopen", "external_search.ssrf_safe_urlopen",
    "http_client.vendor_urlopen", "http_client.public_urlopen",
)


def check_response_iteration(source: Source) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(source.tree):
        if not isinstance(node, ast.With):
            continue
        urlopen_vars = {
            item.optional_vars.id
            for item in node.items
            if isinstance(item.context_expr, ast.Call)
            and _call_name(item.context_expr) in _OPENERS
            and isinstance(item.optional_vars, ast.Name)
        }
        findings.extend(
            f"{source.rel}:{sub.lineno}: unbounded `for ... in {sub.iter.id}:` over HTTP response; read with explicit byte cap"
            for sub in ast.walk(node)
            if isinstance(sub, ast.For) and isinstance(sub.iter, ast.Name) and sub.iter.id in urlopen_vars
        )
    if source.rel == "ai_assistant/providers.py":
        findings.extend(
            f"{source.rel}:{node.lineno}: unbounded `for ... in resp:` over SSE stream; use bounded readline()"
            for node in ast.walk(source.tree)
            if isinstance(node, ast.For) and isinstance(node.iter, ast.Name) and node.iter.id == "resp"
        )
    return findings


# 20. Raw .put_object() calls outside storage/, backup/, and explicit non-transactional allowlist
_PUT_OBJECT_ALLOWLIST = {
    ("modules/agendas/packets.py", "_get_or_render_packet_bytes"),
    ("modules/agendas/packets.py", "get_or_render_minutes_bytes"),
    ("modules/agendas/document_edits.py", "update_document"),
}


def check_raw_put_object(source: Source) -> list[str]:
    if source.rel.startswith(("storage/", "backup/")):
        return []
    return [
        f"{source.rel}:{sub.lineno}: raw .put_object() in {node.name}(); use staged_object() from app.storage"
        for node in functions(source.tree)
        if (source.rel, node.name) not in _PUT_OBJECT_ALLOWLIST
        for sub in _iter_same_scope_calls(node)
        if isinstance(sub.func, ast.Attribute) and sub.func.attr == "put_object"
    ]


# 21. Legacy _EMAIL_RE regexes
def check_legacy_email_regex(source: Source) -> list[str]:
    if not re.search(r"(?<![A-Z0-9_])_EMAIL_RE\b", source.text):
        return []
    return [f"{source.rel}: legacy _EMAIL_RE found; use Email from app.values.bounded_types, or validate_optional_email"]


# 22. Depends(require_not_demo_mode) leaks `action` query param into OpenAPI
def check_demo_mode_dependency(source: Source) -> list[str]:
    findings: list[str] = []
    for node in _calls(source.tree):
        if _call_name(node) != "Depends" or not node.args:
            continue
        arg0 = node.args[0]
        if isinstance(arg0, ast.Name) and arg0.id == "require_not_demo_mode":
            findings.append(
                f"{source.rel}:{node.lineno}: Depends(require_not_demo_mode) is forbidden; call require_not_demo_mode() directly or use middleware"
            )
        elif isinstance(arg0, ast.Call) and _call_name(arg0) == "require_not_demo_mode":
            findings.append(
                f"{source.rel}:{node.lineno}: Depends(require_not_demo_mode(...)) is forbidden; call require_not_demo_mode() directly"
            )
    return findings


# 26. Admin/infra/staff mutating endpoints & all DELETE endpoints must emit record_audit(...) or # audit-exempt:
# The function a route returns (`return add_notice(...)`, in the same file) counts as part of the route.
_AUDIT_REQUIRED_FILES = {
    "accounts/users.py",
    "integrations/google_cloud.py",
    "integrations/notification_routing.py",
    "integrations/print_mail.py",
    "integrations/smtp_settings.py",
    "messages/webhooks.py",
    "setup/updates.py",
    "registry/__init__.py",
    "registry/routes.py",
    "backup/archive.py",
    "backup/offsite.py",
    "backup/demo.py",
    "backup/storage_admin.py",
}
_AUDIT_ALLOWLIST = {
    ("integrations/google_cloud.py", "validate_google_cloud_key"),
    ("integrations/smtp_settings.py", "test_email_config"),
}
_STAFF_AUTH_RE = re.compile(
    r"\b(?:require_admin|require_infra_admin|require_staff|require_ai_user|require_billing_staff|require_utilities_staff|require_pdf_tools|require_document_staff|require_licensing_staff|require_all_permissions)\b"
    r"|require_permission\((?![\s'\"]*(?:permits|complaints)\.submit['\"\s]*\))"
)


def _returned_function(source: Source, route: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Source of the function in this file that the route's last statement returns a call to, or ""."""
    last = route.body[-1]
    if not (isinstance(last, ast.Return) and isinstance(last.value, ast.Call) and isinstance(last.value.func, ast.Name)):
        return ""
    name = last.value.func.id
    return next((_segment(source, n) for n in source.tree.body if isinstance(n, ast.FunctionDef) and n.name == name), "")


def check_audited_mutations(source: Source) -> list[str]:
    findings: list[str] = []
    for node in functions(source.tree):
        decs = [ast.unparse(d) for d in node.decorator_list]
        is_del = any(".delete(" in d for d in decs)
        is_post_patch = any(m in d for d in decs for m in (".post(", ".patch(", ".put("))
        if not (is_del or is_post_patch) or (source.rel, node.name) in _AUDIT_ALLOWLIST:
            continue
        fsrc = _segment(source, node)
        must_audit = (
            source.rel in _AUDIT_REQUIRED_FILES
            or is_del
            or (is_post_patch and bool(_STAFF_AUTH_RE.search(fsrc)))
        )
        audited = fsrc + _returned_function(source, node)
        if must_audit and not re.search(r"record_(audit|event)\(|# audit-exempt:", audited):
            findings.append(
                f"{source.rel}:{node.lineno}: mutating route {node.name}() must call record_audit() or declare # audit-exempt: <reason>"
            )
    return findings


# 28. Unbounded threading.Thread spawning (must use bounded ThreadPoolExecutor)
def check_raw_threads(source: Source) -> list[str]:
    return [
        f"{source.rel}:{node.lineno}: raw threading.Thread() found; use a bounded ThreadPoolExecutor"
        for node in _calls(source.tree)
        if _call_name(node) == "threading.Thread"
    ]


def _resolve_dict_keys(source: Source, expr: ast.Dict, seen: frozenset[tuple[str, str]]) -> set[str] | None:
    keys: set[str] = set()
    for key, value in zip(expr.keys, expr.values, strict=True):
        if key is None:
            nested = _resolve_header_keys(source, value, _seen=seen)
            if nested is None:
                return None
            keys.update(nested)
        elif isinstance(key, ast.Constant) and isinstance(key.value, str):
            keys.add(key.value.lower())
    return keys


def _assigned_value(tree: ast.Module, name: str) -> ast.expr | None:
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets):
            return stmt.value
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == name:
            return stmt.value
    return None


def _imported_header_source(source: Source, name: str) -> tuple[Source, str] | None:
    for stmt in source.tree.body:
        if not (isinstance(stmt, ast.ImportFrom) and stmt.level > 0 and stmt.module):
            continue
        for alias in stmt.names:
            if (alias.asname or alias.name) != name:
                continue
            base = (API_APP / source.rel).parent
            for _ in range(stmt.level - 1):
                base = base.parent
            target_path = base / f"{stmt.module.replace('.', '/')}.py"
            if target_path.is_file():
                return read_source(target_path), alias.name
    return None


def _resolve_header_keys(
    source: Source,
    expr: ast.expr,
    *,
    _seen: frozenset[tuple[str, str]] = frozenset(),
) -> set[str] | None:
    if isinstance(expr, ast.Dict):
        return _resolve_dict_keys(source, expr, _seen)
    if not isinstance(expr, ast.Name) or (source.rel, expr.id) in _seen:
        return None
    next_seen = _seen | {(source.rel, expr.id)}
    if (assigned := _assigned_value(source.tree, expr.id)) is not None:
        return _resolve_header_keys(source, assigned, _seen=next_seen)
    if (imported := _imported_header_source(source, expr.id)) is not None:
        target_src, target_name = imported
        return _resolve_header_keys(target_src, ast.Name(id=target_name), _seen=next_seen)
    return None


# 29. HTMLResponse must explicitly set CSP and X-Content-Type-Options (nginx skips security_headers.conf on /api/)
_REQUIRED_HTML_HEADERS = frozenset({"content-security-policy", "x-content-type-options"})


def check_html_response_headers(source: Source) -> list[str]:
    findings: list[str] = []
    for node in _calls(source.tree):
        if _call_name(node).split(".")[-1] != "HTMLResponse":
            continue
        headers_kw = next((kw for kw in node.keywords if kw.arg == "headers"), None)
        keys = _resolve_header_keys(source, headers_kw.value) if headers_kw is not None else None
        if keys is None or not (keys >= _REQUIRED_HTML_HEADERS):
            findings.append(
                f"{source.rel}:{node.lineno}: HTMLResponse must set explicit Content-Security-Policy and X-Content-Type-Options headers"
            )
    return findings


FILE_RULES = (
    check_backup_route_guards,
    check_download_nosniff,
    check_content_disposition,
    check_weak_url_validators,
    check_email_list_splitting,
    check_model_str_fields,
    check_raw_urlopen,
    check_vendor_urlopen,
    check_raw_storage_client,
    check_form_strings,
    check_response_iteration,
    check_model_str_lists,
    check_blocking_async_calls,
    check_io_inside_db_checkout,
    check_model_collections,
    check_model_floats,
    check_public_query_strings,
    check_raw_put_object,
    check_legacy_email_regex,
    check_demo_mode_dependency,
    check_audited_mutations,
    check_raw_threads,
    check_html_response_headers,
)


def read_source(path: Path) -> Source:
    text = path.read_text(encoding="utf-8")
    return Source(_rel(path), text, ast.parse(text, filename=str(path)))


def check_source(source: Source) -> list[str]:
    return [finding for rule in FILE_RULES for finding in rule(source)]


def check_file(path: Path) -> list[str]:
    return check_source(read_source(path))


_RAW_HTTP_TEST_RE = re.compile(r"/\^https\?:\\/\\//i\.test\(")
_INLINE_SLASH_URL_RE = re.compile(r"startsWith\(\s*['\"]/['\"]\s*\)\s*&&\s*![^&]*startsWith\(\s*['\"]//['\"]\s*\)")
_DANGEROUS_DOM_RE = re.compile(
    r"\bdangerouslySetInnerHTML\b|\.(?:inner|outer)HTML\s*=|\binsertAdjacentHTML\s*\(|\bdocument\.write\s*\(|\beval\s*\(|\bnew\s+Function\s*\("
)
_LOC_HREF_ASSIGN_RE = re.compile(r"\b(?:window\.)?location\.href\s*=\s*([^;\n]+)")
_LOC_CALL_RE = re.compile(r"\b(?:window\.)?location\.(?:replace|assign)\s*\(\s*([^)\n]+)\)")
_SAFE_LOC_RHS_RE = re.compile(r"^(?:['\"`]/|safeHttpUrl\s*\(|safe[A-Za-z0-9_]*\b|candidate\.includes\b|dest\b)")


WEB_SUFFIXES = (".js", ".jsx", ".ts", ".tsx")


def _is_module(rel: str, name: str) -> bool:
    """Whether ``rel`` is the web file ``name``, in JavaScript or TypeScript."""
    return rel.endswith(tuple(f"{name}{suffix}" for suffix in WEB_SUFFIXES))


# 10. Raw http(s) regex test
def check_raw_http_test(rel: str, line: str) -> str | None:  # noqa: ARG001
    if _RAW_HTTP_TEST_RE.search(line):
        return "inline /^https?:\\/\\//i.test(...) URL check; use safeHttpUrl() from safeUrl.js"
    return None


# 10b. Inline relative-path check
def check_inline_slash_url(rel: str, line: str) -> str | None:
    if not _is_module(rel, "RichTextContent") and _INLINE_SLASH_URL_RE.search(line):
        return "inline startsWith('/') URL check; use safeHttpUrl() from safeUrl.js"
    return None


# 13. Dangerous DOM/eval sinks
def check_dom_sinks(rel: str, line: str) -> str | None:  # noqa: ARG001
    if _DANGEROUS_DOM_RE.search(line):
        return "dangerous DOM/eval sink found; avoid raw HTML/eval execution"
    return None


# 14a. location.href assignment
def check_location_assignment(rel: str, line: str) -> str | None:  # noqa: ARG001
    match = _LOC_HREF_ASSIGN_RE.search(line)
    if match and not _SAFE_LOC_RHS_RE.match(rhs := match.group(1).strip()):
        return f"unvalidated location.href assignment ({rhs}); validate via safeHttpUrl() first"
    return None


# 14b. location.replace / location.assign
def check_location_call(rel: str, line: str) -> str | None:
    match = _LOC_CALL_RE.search(line)
    if not match:
        return None
    arg = match.group(1).strip()
    if _SAFE_LOC_RHS_RE.match(arg) or (_is_module(rel, "home") and arg.startswith("raw.includes(")):
        return None
    return f"unvalidated location.replace/assign ({arg}); validate via safeHttpUrl() or use a static '/' path"


LINE_RULES = (
    check_raw_http_test,
    check_inline_slash_url,
    check_dom_sinks,
    check_location_assignment,
    check_location_call,
)


def check_frontend_file(path: Path) -> list[str]:
    rel = path.relative_to(ROOT).as_posix()
    if _is_module(rel, "safeUrl") or ".test." in path.name or "__tests__" in path.parts:
        return []
    findings: list[str] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        findings.extend(f"{rel}:{lineno}: {message}" for rule in LINE_RULES if (message := rule(rel, line)))
    return findings


# Where each included file comes from. security_headers.conf is left as an include.
NGINX_CONFIGS = ("web/nginx.conf", "web/nginx.demo.conf")
_NGINX_INCLUDES = {
    "/etc/nginx/nginx_http_common.conf": "web/nginx_http_common.conf",
    "/etc/nginx/nginx_server_common.conf": "web/nginx_server_common.conf",
    "/etc/nginx/nginx_rate_limits.conf": "web/nginx_rate_limits.conf",
}
# Optional files only one configuration is given (included with a trailing `*`, so nginx allows none).
_NGINX_OPTIONAL_INCLUDES = {
    "web/nginx.demo.conf": {"/etc/nginx/page_extras.conf": "web/demo_page_extras.conf"},
}
_NGINX_INCLUDE_RE = re.compile(r"include (/etc/nginx/[\w./-]+?\.conf)(\*?);")


def read_nginx_config(cfg_rel: str) -> str:
    """The configuration as nginx sees it, with the shared files put where they are included."""
    optional = _NGINX_OPTIONAL_INCLUDES.get(cfg_rel, {})

    def expand(match: re.Match[str]) -> str:
        target, wildcard = match.groups()
        source = optional.get(target) if wildcard else _NGINX_INCLUDES.get(target)
        if source is None:
            return "" if wildcard else match.group(0)
        return _NGINX_INCLUDE_RE.sub(expand, (ROOT / source).read_text(encoding="utf-8"))

    return _NGINX_INCLUDE_RE.sub(expand, (ROOT / cfg_rel).read_text(encoding="utf-8"))


# 15 and 19. (text the expanded nginx configuration must hold, finding when any is absent)
_NGINX_REQUIRED = (
    (("change-password",), "missing rate-limit coverage for /api/change-password"),
    (
        ("records/public/files/[0-9]+/download",),
        "missing rate-limit coverage for /api/records/public/files/{id}/download",
    ),
    (
        ("agendas/public/[0-9]+/(packet|packet-print|minutes)\\.pdf", "zone=heavy_pdf"),
        "missing heavy_pdf rate-limit coverage for /api/agendas/public/{id}/(packet|packet-print|minutes).pdf",
    ),
    (
        ("location = /api/ai/public/command/stream", "proxy_buffering off;"),
        "missing dedicated unbuffered SSE location = /api/ai/public/command/stream",
    ),
)


def check_app_rate_limit() -> list[str]:
    if '"/api/change-password"' not in (API_APP / "limits/rate_limit.py").read_text(encoding="utf-8"):
        return ["api/app/limits/rate_limit.py: missing rate-limit rule for POST /api/change-password"]
    return []


def check_nginx_rules() -> list[str]:
    findings: list[str] = []
    for cfg_rel in NGINX_CONFIGS:
        cfg_src = read_nginx_config(cfg_rel)
        findings.extend(
            f"{cfg_rel}: {message}"
            for needed, message in _NGINX_REQUIRED
            if not all(text in cfg_src for text in needed)
        )
    return findings


def _app_source(rel_path: str) -> str:
    return (API_APP / rel_path).read_text(encoding="utf-8")


def _find_function(src: str, fn_name: str) -> str | None:
    node = next((n for n in functions(ast.parse(src)) if n.name == fn_name), None)
    return None if node is None else ast.get_source_segment(src, node) or ""


# 23a. Demo-mode infra guard and daily jobs
def check_demo_mode_in_main() -> list[str]:
    findings: list[str] = []
    main_src = _app_source("main.py")
    if 'app.middleware("http")(demo_mode_infra_guard_middleware)' not in main_src:
        findings.append("api/app/main.py: missing demo_mode_infra_guard_middleware")
    if _find_function(_app_source("middleware/demo_mode.py"), "demo_mode_infra_guard_middleware") is None:
        findings.append("api/app/middleware/demo_mode.py: missing demo_mode_infra_guard_middleware()")
    daily = _find_function(_app_source("background.py"), "run_daily_jobs_for_all_tenants")
    if daily is None or "is_demo_mode()" not in daily[:300]:
        findings.append("api/app/background.py: run_daily_jobs_for_all_tenants must short-circuit on is_demo_mode()")
    return findings


# 23b. AI tools blocked in demo mode
def check_demo_blocked_tools() -> list[str]:
    src = _app_source("ai_assistant/catalog.py")
    closed = _find_function(src, "_closed_in_demo") or ""
    access = _find_function(src, "check_tool_access") or ""
    if "is_demo_mode() and tool.closed_in_demo" not in closed or "if _closed_in_demo(tool):" not in access:
        return ["api/app/ai_assistant/catalog.py: check_tool_access must refuse tools that are closed in demo mode"]
    return []


# 24. Public AI command audit-log suppression
def check_public_ai_audit() -> list[str]:
    if "if not public_mode:" not in _app_source("ai_assistant/conversation.py"):
        return ["api/app/ai_assistant/conversation.py: run_command must guard record_audit with `if not public_mode:`"]
    return []


# 25. Scheduled/background jobs must check is_demo_mode() (and is_module_enabled() when module-scoped)
_JOB_CHECKS = (
    # This job asks _kinds_charged_daily() which modules are on (checked below), as its preview does.
    ("payments/late_fees.py", "run_daily_late_fees_and_delinquency", True, False),
    ("payments/late_fees.py", "_kinds_charged_daily", False, True),
    ("modules/permits/reports/operational.py", "run_daily_compliance_digest", True, True),
    ("modules/permits/renewals/renewing.py", "run_recurring_renewals", True, True),
    ("modules/communications/notices/publishing.py", "run_scheduled_publishing", True, True),
    ("modules/agendas/publishing.py", "run_scheduled_publishing", True, True),
    ("sla.py", "run_sla_escalation_digest", True, True),
    ("backup/offsite.py", "run_scheduled_offsite_backup", True, False),
    ("backup/offsite.py", "run_retention_policies", True, False),
)


def check_scheduled_jobs() -> list[str]:
    findings: list[str] = []
    for rel_path, fn_name, req_demo, req_mod in _JOB_CHECKS:
        fn_seg = _find_function(_app_source(rel_path), fn_name)
        if fn_seg is None:
            findings.append(f"api/app/{rel_path}: missing scheduled job {fn_name}()")
            continue
        if req_demo and "is_demo_mode()" not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must check is_demo_mode()")
        if req_mod and "is_module_enabled(" not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must check is_module_enabled()")
    late_fees = _find_function(_app_source("payments/late_fees.py"), "run_daily_late_fees_and_delinquency")
    if late_fees and "_kinds_charged_daily()" not in late_fees:
        findings.append("api/app/payments/late_fees.py: run_daily_late_fees_and_delinquency() must charge only _kinds_charged_daily()")
    return findings


# 27. Row-locking invariants on critical payment & user mutations
_ROW_LOCK_CHECKS = (
    ("modules/permits/fees/online_payments.py", "_mark_permit_paid"),
    ("modules/reservations/online_payments.py", "_mark_reservation_paid"),
    ("modules/spots/online_payments.py", "_mark_spot_order_paid"),
    ("modules/reservations/online_payments.py", "_mark_program_registration_paid"),
    ("payments/bill_checkout.py", "_mark_bill_paid"),
    ("payments/late_fee_queries.py", "lock_overdue_bills"),
    ("payments/bill_queries.py", "lock_bill"),
    ("payments/bill_queries.py", "lock_bill_to_delete"),
    ("auth/user_queries.py", "lock_user"),
    ("auth/user_queries.py", "lock_active_admins"),
)

# A lock taken by a helper protects nothing unless the change still calls it.
_ROW_LOCK_CALLERS = (
    ("payments/late_fees.py", "apply_late_fees_impl", "queries.lock_overdue_bills("),
    ("payments/bills.py", "_lock_bill_for_edit", "bill_queries.lock_bill("),
    ("payments/bills.py", "delete_bill", "bill_queries.lock_bill_to_delete("),
    ("payments/bills.py", "apply_bill_payment", "bill_queries.lock_bill("),
    ("payments/refunds.py", "record_bill_refund", "bill_queries.lock_bill("),
    ("payments/refunds.py", "reopen_bill", "bill_queries.lock_bill("),
    ("accounts/users.py", "change_account", "_lock_account_to_change("),
    ("accounts/users.py", "_lock_account_to_change", "user_queries.lock_active_admins("),
    ("accounts/users.py", "_lock_account_to_change", "user_queries.lock_user("),
    ("accounts/users.py", "reset_password", "user_queries.lock_user("),
    ("accounts/users.py", "delete_user", "user_queries.lock_user("),
)


def check_row_locks() -> list[str]:
    findings: list[str] = []
    for rel_path, fn_name in _ROW_LOCK_CHECKS:
        fn_seg = _find_function(_app_source(rel_path), fn_name)
        if fn_seg is None:
            findings.append(f"api/app/{rel_path}: missing {fn_name}(), which must lock rows with FOR UPDATE")
        elif "FOR UPDATE" not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must use row-level FOR UPDATE locking")
    for rel_path, fn_name, call in _ROW_LOCK_CALLERS:
        fn_seg = _find_function(_app_source(rel_path), fn_name)
        if fn_seg is None or call not in fn_seg:
            findings.append(f"api/app/{rel_path}: {fn_name}() must lock the row by calling {call.rstrip('(')}()")
    return findings


def check_public_cache_vary_host() -> list[str]:
    fn_seg = _find_function(_app_source("middleware/request_log.py"), "_add_cache_headers")
    if fn_seg is None:
        return ["api/app/middleware/request_log.py: missing _add_cache_headers()"]
    if '"public"' not in fn_seg or '"Host"' not in fn_seg or '"Vary"' not in fn_seg:
        return [
            "api/app/middleware/request_log.py: _add_cache_headers() must add Vary: Host to every Cache-Control: public response"
        ]
    return []


REPO_RULES = (
    check_app_rate_limit,
    check_nginx_rules,
    check_demo_mode_in_main,
    check_demo_blocked_tools,
    check_public_ai_audit,
    check_scheduled_jobs,
    check_row_locks,
    check_public_cache_vary_host,
)


def _checked_files() -> set[str]:
    """Every file a rule names, so that moving one cannot silently switch its rule off."""
    app_files = (
        URLOPEN_ALLOWLIST
        | VENDOR_HOST_ALLOWLIST
        | _AUDIT_REQUIRED_FILES
        | set(BACKUP_INFRA_ROUTES)
        | set(BACKUP_NO_DEMO_ROUTES)
        | {rel for rel, _ in _PUT_OBJECT_ALLOWLIST | _AUDIT_ALLOWLIST | set(SQL_TEXT_ALLOWLIST)}
        | {rel for rel, *_ in _JOB_CHECKS}
        | {rel for rel, _ in _ROW_LOCK_CHECKS}
        | {"main.py", "limits/rate_limit.py", "ai_assistant/providers.py", "ai_assistant/conversation.py",
           "middleware/demo_mode.py", "middleware/request_log.py"}
    )
    nginx_files = set(NGINX_CONFIGS) | set(_NGINX_INCLUDES.values())
    nginx_files |= {source for extras in _NGINX_OPTIONAL_INCLUDES.values() for source in extras.values()}
    return {f"api/app/{rel}" for rel in app_files} | nginx_files


def check_missing_files() -> list[str]:
    findings = [f"{rel}: file named by a rule is missing" for rel in sorted(_checked_files()) if not (ROOT / rel).is_file()]
    if not WEB_SRC.is_dir():
        findings.append("web/src: folder is missing")
    for routes in (BACKUP_INFRA_ROUTES, BACKUP_NO_DEMO_ROUTES):
        for rel, names in routes.items():
            path = API_APP / rel
            if not path.is_file():
                continue
            defined = {n.name for n in functions(ast.parse(path.read_text(encoding="utf-8")))}
            findings.extend(f"api/app/{rel}: missing guarded route {name}()" for name in sorted(names - defined))
    return findings


def main() -> int:
    # The repository rules read the named files, so they run only when all of them are there.
    all_findings = check_missing_files()
    if not all_findings:
        for rule in REPO_RULES:
            all_findings.extend(rule())
    sources = [read_source(path) for path in sorted(API_APP.rglob("*.py"))]
    for source in sources:
        all_findings.extend(check_source(source))
    all_findings.extend(check_sql_text([Parsed(source.rel, source.tree) for source in sources]))
    for suffix in WEB_SUFFIXES:
        for path in sorted(WEB_SRC.rglob(f"*{suffix}")):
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
