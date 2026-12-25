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
import glob
import os
import re
import unittest
from pathlib import Path

from tests.support.paths import REPO
from tests.support.web_source import MARKUP, SOURCE, source_file, source_files

ROOT = REPO

REPO_ROOT = REPO

def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

ROOT_2 = str(REPO)

WEB_SRC = os.path.join(ROOT_2, "web", "src")

_REL_IMPORT_RE = re.compile(
    r"(?:import|export)\s+(?:[^'\"]+\s+from\s+)?['\"](\.[^'\"]+)['\"]|import\(\s*['\"](\.[^'\"]+)['\"]\s*\)"
)

_JSX_TAG_RE = re.compile(r"<([A-Z][A-Za-z0-9_]*)[\s/>]")

_IMPORT_RE = re.compile(r"import\s+(?:([A-Za-z0-9_]+)\s*,?\s*)?(?:\{([^}]+)\})?\s*from\s+['\"][^'\"]+['\"]")

_DECL_RE = re.compile(r"(?:function|class|const|let|var)\s+([A-Z][A-Za-z0-9_]*)\b")


class FrontendTests(unittest.TestCase):
    def test_all_portal_languages_share_same_keys(self):
        src = source_file("home").read_text(encoding="utf-8")
        langs = ("es", "fr", "so", "hmn")
        key_sets = {}
        for lang in langs:
            m = re.search(rf"\b{lang}:\s*\{{(.*?)\n  \}}", src, re.DOTALL)
            self.assertIsNotNone(m, f"Missing translation block for '{lang}' in home")
            keys = set(re.findall(r"^\s*'([^']+)':\s*'", m.group(1), re.MULTILINE))
            self.assertGreater(len(keys), 10, f"Too few translation keys for '{lang}'")
            key_sets[lang] = keys

        base = key_sets["es"]
        for lang in ("fr", "so", "hmn"):
            missing = base - key_sets[lang]
            self.assertEqual(missing, set(), f"Missing keys in '{lang}': {sorted(missing)}")

    def test_frontend_uses_safe_http_url(self):
        chrome = source_file("core/PublicChrome").read_text(encoding="utf-8")
        self.assertIn("safeHttpUrl", chrome)
        self.assertNotIn("/^https?:\\/\\//i.test", chrome)

    def test_auth_modal_and_home_use_safe_app_redirect_and_allowlisted_sso_errors(self) -> None:
        auth_modal = source_file("public/AuthModal").read_text(encoding="utf-8")
        home = source_file("home").read_text(encoding="utf-8")

        self.assertIn("safeAppRedirectPath", auth_modal)
        self.assertNotIn("nextUrl.startsWith('/app')", auth_modal)

        self.assertIn("safeAppRedirectPath", home)
        self.assertNotIn("params.get('next').startsWith('/app')", home)
        self.assertNotIn("`Microsoft 365 sign-in failed (${ssoErr}).`", home)
        self.assertIn("SSO_ERROR_MESSAGES", home)

    def test_theme_validates_hex_colors_before_set_property(self):
        src = source_file("core/theme").read_text(encoding="utf-8")
        self.assertIn("export function sanitizeHexColor", src)
        self.assertIn("sanitizeHexColor(theme.theme_primary", src)
        self.assertIn("sanitizeHexColor(theme.theme_secondary", src)
        self.assertIn("sanitizeHexColor(theme.theme_header_bg", src)

    def test_web_relative_imports_exist(self):
        files = [str(path) for path in source_files()]
        self.assertGreater(len(files), 0)
        broken = []
        for path in sorted(files):
            with open(path, encoding="utf-8") as f:
                txt = f.read()
            for m in _REL_IMPORT_RE.finditer(txt):
                rel = m.group(1) or m.group(2)
                target = os.path.normpath(os.path.join(os.path.dirname(path), rel))
                # A converted file keeps the name its importers use: ./x.js or ./x.jsx finds x.ts or x.tsx.
                stem, extension = os.path.splitext(target)
                if extension not in (".js", ".jsx"):
                    stem = target
                if not (os.path.isfile(target) or any(os.path.isfile(stem + s) for s in SOURCE)):
                    broken.append((os.path.relpath(path, WEB_SRC), rel))
        self.assertEqual(broken, [], f"Broken relative imports found: {broken}")

    def test_jsx_components_are_imported_or_declared(self):
        # .tsx is left to tsc and ESLint's react/jsx-no-undef: this text search would take <User> in a type for a tag.
        files = glob.glob(os.path.join(WEB_SRC, "**", "*.jsx"), recursive=True)
        missing = []
        for path in sorted(files):
            with open(path, encoding="utf-8") as f:
                txt = f.read()
            defined = set(_DECL_RE.findall(txt))
            # Allow destructured component props like `{ as: Tag = 'span' }`
            for m in re.finditer(r":\s*([A-Z][A-Za-z0-9_]*)\s*(?:=|,|\})", txt):
                defined.add(m.group(1))
            # A component passed as a prop, on its own line of a destructured parameter list
            defined.update(re.findall(r"^\s*([A-Z][A-Za-z0-9_]*),\s*$", txt, re.M))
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
        files = [str(p) for p in source_files(Path(WEB_SRC) / "modules", MARKUP) if p.stem.endswith("Page")]
        unsynced = []
        id_prop_re = re.compile(r"\binitial(?:Id|FormId|NoticeId|SectionId|ItemId)\b")
        sync_re = re.compile(r"\b(?:useUrlItemId|pushAppUrl|history\.pushState|onNavigate)\b")
        for path in sorted(files):
            with open(path, encoding="utf-8") as f:
                txt = f.read()
            if id_prop_re.search(txt) and not sync_re.search(txt):
                unsynced.append(os.path.relpath(path, WEB_SRC))
        self.assertEqual(
            unsynced,
            [],
            f"Pages accept an initial item ID but never push item URLs: {unsynced}",
        )

    def test_input_values_are_read_before_state_updaters(self):
        """React may restore a controlled input before a queued updater runs, losing the change."""
        lazy = re.compile(r"\bset[A-Z]\w*\(\(?\w+\)? =>[^\n]*\b(?:e|ev|evt|event)\.target\.(?:value|checked)\b")
        self.assertRegex("setForm((f) => ({ ...f, on: e.target.checked }))", lazy)
        found = []
        for path in map(str, source_files(suffixes=MARKUP)):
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
        """The link and picture URL validators must reject backslash and percent-encoded backslash URLs."""
        # Links are checked in RichTextContent, pictures by the shared sameSiteImageSrc in safeUrl.js.
        for name in ("core/RichTextContent", "core/safeUrl"):
            src = source_file(name).read_text(encoding="utf-8")
            self.assertIn("/%5c/i.test(s)", src)
            self.assertIn("s.includes('\\\\')", src)


class TypeScriptOnlyTests(unittest.TestCase):
    def test_no_javascript_in_the_web_app_outside_its_tests(self):
        """Only TypeScript is type-checked, so a JavaScript file would go unchecked. Tests may be either."""
        javascript = [
            path.relative_to(WEB_SRC).as_posix()
            for path in source_files(Path(WEB_SRC), (".js", ".jsx", ".mjs", ".cjs"))
        ]
        found = [
            name for name in javascript
            if not (name.startswith("test/") or "__tests__/" in name or ".test." in name)
        ]
        self.assertEqual(found, [], "Write these in TypeScript (docs/TYPESCRIPT.md)")
