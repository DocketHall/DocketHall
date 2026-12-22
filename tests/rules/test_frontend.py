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

"""Frontend."""

from __future__ import annotations

import ast
import compileall
import glob
import os
import re
import unittest

from tests.support.paths import REPO

HOME_JSX = REPO / "web" / "src" / "home.jsx"

ROOT = REPO

REPO_ROOT = REPO

def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

ROOT_2 = str(REPO)

API_APP = os.path.join(ROOT_2, "api", "app")

WEB_SRC = os.path.join(ROOT_2, "web", "src")

_REL_IMPORT_RE = re.compile(
    r"(?:import|export)\s+(?:[^'\"]+\s+from\s+)?['\"](\.[^'\"]+)['\"]|import\(\s*['\"](\.[^'\"]+)['\"]\s*\)"
)

_JSX_TAG_RE = re.compile(r"<([A-Z][A-Za-z0-9_]*)[\s/>]")

_IMPORT_RE = re.compile(r"import\s+(?:([A-Za-z0-9_]+)\s*,?\s*)?(?:\{([^}]+)\})?\s*from\s+['\"][^'\"]+['\"]")

_DECL_RE = re.compile(r"(?:function|class|const|let|var)\s+([A-Z][A-Za-z0-9_]*)\b")


class FrontendTests(unittest.TestCase):
    def test_all_portal_languages_share_same_keys(self):
        src = HOME_JSX.read_text(encoding="utf-8")
        langs = ("es", "fr", "so", "hmn")
        key_sets = {}
        for lang in langs:
            m = re.search(rf"\b{lang}:\s*\{{(.*?)\n  \}}", src, re.DOTALL)
            self.assertIsNotNone(m, f"Missing translation block for '{lang}' in home.jsx")
            keys = set(re.findall(r"^\s*'([^']+)':\s*'", m.group(1), re.MULTILINE))
            self.assertGreater(len(keys), 10, f"Too few translation keys for '{lang}'")
            key_sets[lang] = keys

        base = key_sets["es"]
        for lang in ("fr", "so", "hmn"):
            missing = base - key_sets[lang]
            self.assertEqual(missing, set(), f"Missing keys in '{lang}': {sorted(missing)}")

    def test_nginx_configs_rate_limit_change_password_and_public_record_downloads(self) -> None:
        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        for rel in ("web/nginx.conf", "web/nginx.demo.conf"):
            cfg = (ROOT / rel).read_text(encoding="utf-8").replace(
                "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
            )
            self.assertIn("change-password", cfg, f"{rel} missing /api/change-password rate limit")
            self.assertIn(
                "records/public/files/[0-9]+/download",
                cfg,
                f"{rel} missing public record file download rate limit",
            )

    def test_frontend_uses_safe_http_url(self):
        chrome = (ROOT / "web" / "src" / "core" / "PublicChrome.jsx").read_text(encoding="utf-8")
        help_docs = (ROOT / "web" / "src" / "core" / "HelpDocsPage.jsx").read_text(encoding="utf-8")
        self.assertIn("safeHttpUrl", chrome)
        self.assertNotIn("/^https?:\\/\\//i.test", chrome)
        self.assertIn("safeHttpUrl(lm[2])", help_docs)

    def test_demo_nginx_scopes_sub_filter_and_hardens_headers(self) -> None:
        conf = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8")
        self.assertIn("server_tokens off;", conf)
        self.assertNotIn("172.16.0.0/12", conf)
        self.assertNotIn("10.0.0.0/8", conf)

        # sub_filter must not appear before the public location blocks (server-level)
        public_idx = conf.index("location = / {")
        self.assertNotIn("sub_filter", conf[:public_idx])

        # sub_filter must not appear in /app or /api/ blocks
        app_idx = conf.index("location ~ ^/app(/.*)?$ {")
        self.assertNotIn("sub_filter", conf[app_idx:])

        auth_idx = conf.index("location = /_auth {")
        auth_block = conf[auth_idx : auth_idx + 450]
        self.assertIn("proxy_set_header X-Real-IP         $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", auth_block)

    def test_auth_modal_and_home_use_safe_app_redirect_and_allowlisted_sso_errors(self) -> None:
        auth_modal = (ROOT / "web" / "src" / "public" / "AuthModal.jsx").read_text(encoding="utf-8")
        home = (ROOT / "web" / "src" / "home.jsx").read_text(encoding="utf-8")

        self.assertIn("safeAppRedirectPath", auth_modal)
        self.assertNotIn("nextUrl.startsWith('/app')", auth_modal)

        self.assertIn("safeAppRedirectPath", home)
        self.assertNotIn("params.get('next').startsWith('/app')", home)
        self.assertNotIn("`Microsoft 365 sign-in failed (${ssoErr}).`", home)
        self.assertIn("SSO_ERROR_MESSAGES", home)

    def test_auth_modal_scrubs_reset_token_from_url_on_mount(self):
        src = _read("web/src/public/AuthModal.jsx")
        # Ensure URLSearchParams deletion of 'reset' happens inside the initialResetToken effect
        self.assertIn("sp.delete('reset')", src)
        self.assertIn("history.replaceState", src)

    def test_theme_validates_hex_colors_before_set_property(self):
        src = _read("web/src/core/theme.js")
        self.assertIn("export function sanitizeHexColor", src)
        self.assertIn("sanitizeHexColor(theme.theme_primary", src)
        self.assertIn("sanitizeHexColor(theme.theme_secondary", src)
        self.assertIn("sanitizeHexColor(theme.theme_header_bg", src)

    def test_nginx_production_and_demo_pdf_and_sse_parity(self) -> None:
        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        prod = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        demo = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )

        self.assertIn("zone=heavy_pdf:", prod)
        self.assertIn("agendas/public/[0-9]+/(packet|minutes)\\.pdf", prod)
        self.assertIn("limit_req zone=heavy_pdf", prod)

        for name, cfg in (("web/nginx.conf", prod), ("web/nginx.demo.conf", demo)):
            self.assertIn(
                "location = /api/ai/public/command/stream",
                cfg,
                f"{name} missing dedicated SSE location for /api/ai/public/command/stream",
            )
            idx = cfg.index("location = /api/ai/public/command/stream")
            block = cfg[idx : idx + 600]
            self.assertIn("proxy_buffering off;", block, f"{name} SSE block missing proxy_buffering off")

    def test_python_compileall(self):
        ok = compileall.compile_dir(API_APP, quiet=1)
        self.assertTrue(ok, "Python compileall failed for api/app")

    def test_web_relative_imports_exist(self):
        files = glob.glob(os.path.join(WEB_SRC, "**", "*.jsx"), recursive=True) + glob.glob(
            os.path.join(WEB_SRC, "**", "*.js"), recursive=True
        )
        self.assertGreater(len(files), 0)
        broken = []
        for path in sorted(files):
            with open(path, "r", encoding="utf-8") as f:
                txt = f.read()
            for m in _REL_IMPORT_RE.finditer(txt):
                rel = m.group(1) or m.group(2)
                target = os.path.normpath(os.path.join(os.path.dirname(path), rel))
                if not (
                    os.path.isfile(target)
                    or os.path.isfile(target + ".js")
                    or os.path.isfile(target + ".jsx")
                ):
                    broken.append((os.path.relpath(path, WEB_SRC), rel))
        self.assertEqual(broken, [], f"Broken relative imports found: {broken}")

    def test_jsx_components_are_imported_or_declared(self):
        files = glob.glob(os.path.join(WEB_SRC, "**", "*.jsx"), recursive=True)
        missing = []
        for path in sorted(files):
            with open(path, "r", encoding="utf-8") as f:
                txt = f.read()
            defined = set(_DECL_RE.findall(txt))
            # Allow destructured component props like `{ as: Tag = 'span' }`
            for m in re.finditer(r":\s*([A-Z][A-Za-z0-9_]*)\s*(?:=|,|\})", txt):
                defined.add(m.group(1))
            for m in _IMPORT_RE.finditer(txt):
                if m.group(1):
                    defined.add(m.group(1))
                if m.group(2):
                    for part in m.group(2).split(","):
                        part = part.strip()
                        if not part:
                            continue
                        defined.add(part.split(" as ")[-1].strip() if " as " in part else part)
            defined.update({"React", "Suspense", "Fragment", "StrictMode"})
            used = set(_JSX_TAG_RE.findall(txt))
            diff = sorted(used - defined)
            if diff:
                missing.append((os.path.relpath(path, WEB_SRC), diff))
        self.assertEqual(missing, [], f"Unimported JSX components found: {missing}")

    def test_detail_pages_with_initial_id_sync_url(self):
        """Pages accepting an initial item ID prop must update the URL when opening/closing items."""
        files = glob.glob(os.path.join(WEB_SRC, "modules", "**", "*Page.jsx"), recursive=True)
        unsynced = []
        id_prop_re = re.compile(r"\binitial(?:Id|FormId|NoticeId|SectionId|ItemId)\b")
        sync_re = re.compile(r"\b(?:useUrlItemId|pushAppUrl|history\.pushState|onNavigate)\b")
        for path in sorted(files):
            with open(path, "r", encoding="utf-8") as f:
                txt = f.read()
            if id_prop_re.search(txt) and not sync_re.search(txt):
                unsynced.append(os.path.relpath(path, WEB_SRC))
        self.assertEqual(
            unsynced,
            [],
            f"Pages accept an initial item ID but never push item URLs: {unsynced}",
        )

    def test_no_undefined_private_names_with_star_imports(self):
        """Ensure `_`-prefixed names in modules using `import *` are explicitly imported or in `__all__`."""
        def _star_exported_private_names(file_path, imp_node):
            if not imp_node.module:
                return set()
            base_dir = os.path.dirname(file_path)
            for _ in range(max(0, imp_node.level - 1)):
                base_dir = os.path.dirname(base_dir)
            mod_rel = imp_node.module.replace(".", os.sep)
            for cand in (
                os.path.join(base_dir, mod_rel + ".py"),
                os.path.join(base_dir, mod_rel, "__init__.py"),
            ):
                if not os.path.isfile(cand):
                    continue
                with open(cand, "r", encoding="utf-8") as mf:
                    mod_tree = ast.parse(mf.read(), cand)
                for stmt in mod_tree.body:
                    if isinstance(stmt, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == "__all__" for t in stmt.targets
                    ):
                        if isinstance(stmt.value, (ast.List, ast.Tuple)):
                            return {
                                elt.value
                                for elt in stmt.value.elts
                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                            }
            return set()

        missing = []
        for path in sorted(glob.glob(os.path.join(API_APP, "**", "*.py"), recursive=True)):
            with open(path, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), path)
            star_imports = [
                n for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names)
            ]
            if not star_imports:
                continue
            defined = set(dir(__builtins__))
            for imp in star_imports:
                defined.update(_star_exported_private_names(path, imp))
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defined.add(n.name)
                    for arg in n.args.posonlyargs + n.args.args + n.args.kwonlyargs:
                        defined.add(arg.arg)
                    if n.args.vararg:
                        defined.add(n.args.vararg.arg)
                    if n.args.kwarg:
                        defined.add(n.args.kwarg.arg)
                elif isinstance(n, ast.ClassDef):
                    defined.add(n.name)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        if a.name != "*":
                            defined.add(a.asname or a.name.split(".")[0])
                elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    defined.add(n.id)
                elif isinstance(n, ast.ExceptHandler) and n.name:
                    defined.add(n.name)
                elif isinstance(n, ast.Global):
                    defined.update(n.names)
            for n in ast.walk(tree):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                    if n.id.startswith("_") and not n.id.startswith("__") and n.id not in defined:
                        missing.append((os.path.relpath(path, ROOT_2), n.lineno, n.id))
        self.assertEqual(missing, [], f"Undefined private names (missed by import *): {missing}")

    def test_input_values_are_read_before_state_updaters(self):
        """React may restore a controlled input before a queued updater runs, losing the change."""
        lazy = re.compile(r"\bset[A-Z]\w*\(\(?\w+\)? =>[^\n]*\b(?:e|ev|evt|event)\.target\.(?:value|checked)\b")
        self.assertRegex("setForm((f) => ({ ...f, on: e.target.checked }))", lazy)
        found = []
        for path in glob.glob(os.path.join(WEB_SRC, "**", "*.jsx"), recursive=True):
            if "__tests__" in path:
                continue
            with open(path, encoding="utf-8") as fh:
                for number, line in enumerate(fh, 1):
                    if lazy.search(line):
                        found.append(f"{os.path.relpath(path, ROOT_2)}:{number}")
        self.assertEqual(found, [], f"Read e.target before calling the state updater: {found}")


class Frontend2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def _func_src(self, rel_path: str, func_name: str) -> str:
        src = self._read(rel_path)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name
        )
        return ast.get_source_segment(src, fn) or ""

    def test_rich_text_url_validators_block_backslashes(self):
        """RichTextContent URL validators must reject backslash and percent-encoded backslash URLs."""
        src = self._read("web/src/core/RichTextContent.jsx")
        self.assertGreaterEqual(src.count("s.includes('\\\\')"), 2)
        self.assertGreaterEqual(src.count("/%5c/i.test(s)"), 2)
