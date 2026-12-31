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

"""Accessibility."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from app.values.field_errors import field_error
from security_guard import read_nginx_config

from tests.support.paths import REPO, stylesheet
from tests.support.web_source import MARKUP, source_file, source_files

REPO_ROOT = REPO

WEB_DIR = REPO_ROOT / "web"

SRC_DIR = WEB_DIR / "src"


class AccessibilityTests(unittest.TestCase):
    @staticmethod
    def _extract_tag_attrs(src: str, start_idx: int) -> str:
        """Read JSX tag attributes from `<tag` start_idx until the closing `>` outside `{...}` and quotes."""
        depth = 0
        quote = None
        i = start_idx
        n = len(src)
        while i < n:
            ch = src[i]
            if quote:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == quote:
                    quote = None
            elif ch in ('"', "'", "`"):
                quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            elif ch == ">" and depth == 0:
                return src[start_idx:i]
            i += 1
        return src[start_idx : min(n, start_idx + 600)]

    def _find_unlabeled_form_controls(self, root_dir: Path, *, allow_prop_wrappers: tuple[str, ...] = ()) -> list[str]:  # noqa: C901
        unlabeled = []
        for path in source_files(root_dir, MARKUP):
            if ".test." in path.name or "__tests__" in path.parts:
                continue
            if path.stem in allow_prop_wrappers:
                continue
            src = path.read_text(encoding="utf-8")
            lines = src.splitlines()
            html_fors = {
                a or b
                for a, b in re.findall(r'htmlFor\s*=\s*(?:["\']([^"\']+)["\']|\{([^}]+)\})', src)
            }
            for m in re.finditer(r"<(input|select|textarea|FileInput)\b", src):
                attrs = self._extract_tag_attrs(src, m.end())
                if re.search(r'type\s*=\s*["\'](hidden|submit|button|reset)["\']', attrs):
                    continue
                if re.search(r'(?:^|\s)hidden(?:\s|=|$)', attrs) or 'aria-hidden="true"' in attrs:
                    continue
                if re.search(r"aria-label|aria-labelledby", attrs):
                    continue
                id_m = re.search(r'\bid\s*=\s*(?:["\']([^"\']+)["\']|\{([^}]+)\})', attrs)
                if id_m and (id_m.group(1) or id_m.group(2)) in html_fors:
                    continue
                line_no = src[: m.start()].count("\n") + 1
                window_before = "\n".join(lines[max(0, line_no - 8) : line_no])
                if window_before.rfind("<label") > window_before.rfind("</label>"):
                    continue
                # core/Field.jsx gives its one child a <label> and an id.
                if re.search(r"<Field\s+label=(?!.*</Field>)", window_before, re.DOTALL):
                    continue
                line = lines[line_no - 1]
                col = m.start() - src.rfind("\n", 0, m.start()) - 1
                if "<label" in line[:col] and "</label>" not in line[line[:col].rfind("<label") : col]:
                    continue
                unlabeled.append(f"{path.relative_to(REPO_ROOT)}:{line_no}: {line.strip()[:80]}")
        return unlabeled

    def test_css_preserves_focus_indicators_and_reduced_motion(self):
        css = stylesheet()
        # Ensure we do not strip focus outlines in app.css
        stripped_outlines = re.findall(r"outline\s*:\s*(?:none|0)\b", css)
        self.assertEqual(
            stripped_outlines,
            [],
            f"Found outline: none/0 in web/app.css (WCAG 2.4.7 Focus Visible): {stripped_outlines}",
        )
        self.assertIn("input:focus-visible", css)
        self.assertIn("scroll-padding-bottom:", css)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)

    def test_public_ai_assistant_accessibility_attributes(self):
        src = source_file("modules/ai_assistant/PublicAiAssistant").read_text(encoding="utf-8")
        self.assertIn("attachDialogA11y", src)
        self.assertIn('aria-label="Ask a question about city services"', src)
        self.assertIn('role="alert"', src)
        self.assertIn('aria-haspopup="dialog"', src)

    def test_public_form_controls_have_accessible_labels(self):
        """Every <input>, <select>, and <textarea> in web/src/public/ must be labeled."""
        unlabeled = self._find_unlabeled_form_controls(SRC_DIR / "public")
        self.assertEqual(unlabeled, [], "Unlabeled public form controls found:\n" + "\n".join(unlabeled))

    def test_core_and_module_form_controls_have_accessible_labels(self):
        """Every <input>, <select>, and <textarea> in web/src/core/, admin/ and modules/ must be labeled."""
        wrappers = ("FileInput", "InlineEditable", "ParcelAutocompleteInput", "TimezoneSelect")  # labeled where they are used
        unlabeled = (
            self._find_unlabeled_form_controls(SRC_DIR / "core", allow_prop_wrappers=wrappers)
            + self._find_unlabeled_form_controls(SRC_DIR / "admin", allow_prop_wrappers=wrappers)
            + self._find_unlabeled_form_controls(SRC_DIR / "modules", allow_prop_wrappers=wrappers)
        )
        self.assertEqual(unlabeled, [], "Unlabeled core/module form controls found:\n" + "\n".join(unlabeled))

    def test_custom_dialogs_have_label_and_escape_handling(self):
        """Every custom role='dialog' in web/src/ must have an accessible name and Escape handling."""
        missing = []
        for path in source_files(SRC_DIR, MARKUP):
            if ".test." in path.name or "__tests__" in path.parts:
                continue
            src = path.read_text(encoding="utf-8")
            if 'role="dialog"' not in src and "role='dialog'" not in src:
                continue
            has_label = bool(re.search(r"aria-labelledby|aria-label", src))
            has_escape = bool(re.search(r"Escape|attachDialogA11y|ModalDialog", src))
            if not has_label or not has_escape:
                missing.append(f"{path.relative_to(REPO_ROOT)} (label={has_label}, escape={has_escape})")
        self.assertEqual(missing, [], "Dialogs missing accessible name or Escape handling:\n" + "\n".join(missing))

    def test_e2e_a11y_suite_enforces_wcag22aa_and_public_routes(self):
        assertions_js = (REPO_ROOT / "e2e" / "fixtures" / "assertions.js").read_text(encoding="utf-8")
        self.assertIn("wcag22aa", assertions_js)
        crawler_js = (REPO_ROOT / "e2e" / "specs" / "10-route-crawler-a11y.spec.js").read_text(encoding="utf-8")
        for route in ("'/agendas'", "'/complaints'", "'/records'", "'/pay'", "'/assistant'", "'/gallery'"):
            self.assertIn(route, crawler_js)
        nginx_conf = read_nginx_config("web/nginx.conf")
        self.assertRegex(
            nginx_conf,
            r"location\s+~\s+\^/\([^)]*\bgallery\b[^)]*\)",
            "web/nginx.conf must route /gallery to index.html",
        )
        css = stylesheet()
        self.assertRegex(css, r"details\s*>\s*summary\s*\{[^}]*min-height:\s*24px")
        self.assertRegex(css, r"\.link-btn\s*\{[^}]*min-height:\s*24px")


@unittest.skipIf(field_error is None, "FastAPI is not installed")
class Accessibility2Tests(unittest.TestCase):
    def test_names_each_field_and_says_the_message_once(self):
        err = field_error("Give an email or a phone number.", "contact_email", "contact_phone")
        self.assertEqual(err.status_code, 400)
        self.assertEqual([d["loc"] for d in err.detail], [["body", "contact_email"], ["body", "contact_phone"]])
        self.assertEqual([d["msg"] for d in err.detail], ["Give an email or a phone number.", ""])

    def test_accepts_a_path_for_custom_questions(self):
        err = field_error("'Dates' is required", ("responses", "dates"))
        self.assertEqual(err.detail[0]["loc"], ["body", "responses", "dates"])
