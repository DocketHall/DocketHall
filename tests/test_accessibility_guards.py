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

"""Static WCAG 2.1 / 2.2 AA accessibility regression guards for DocketHall."""

from pathlib import Path
import re
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = REPO_ROOT / "web"
SRC_DIR = WEB_DIR / "src"


class AccessibilityGuardTests(unittest.TestCase):
    def test_css_preserves_focus_indicators_and_reduced_motion(self):
        css = (WEB_DIR / "app.css").read_text(encoding="utf-8")
        # Ensure we do not strip focus outlines in app.css
        stripped_outlines = re.findall(r"outline\s*:\s*(?:none|0)\b", css)
        self.assertEqual(
            stripped_outlines,
            [],
            f"Found outline: none/0 in web/app.css (WCAG 2.4.7 Focus Visible): {stripped_outlines}",
        )
        self.assertIn(".hero-search:focus-within", css)
        self.assertIn("scroll-padding-bottom:", css)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)

    def test_public_ai_assistant_accessibility_attributes(self):
        src = (SRC_DIR / "core" / "PublicAiAssistant.jsx").read_text(encoding="utf-8")
        self.assertIn("attachDialogA11y", src)
        self.assertIn('aria-label="Ask a question about city services"', src)
        self.assertIn('role="alert"', src)
        self.assertIn('aria-haspopup="dialog"', src)

    def test_public_form_controls_have_accessible_labels(self):
        """Every <input>, <select>, and <textarea> in web/src/public/ must be labeled."""
        public_dir = SRC_DIR / "public"
        unlabeled = []
        for path in sorted(public_dir.rglob("*.jsx")):
            if ".test." in path.name or "__tests__" in path.parts:
                continue
            src = path.read_text(encoding="utf-8")
            lines = src.splitlines()
            html_fors = set(re.findall(r'htmlFor\s*=\s*["\']([^"\']+)["\']', src))
            for idx, line in enumerate(lines, 1):
                for m in re.finditer(r"<(input|select|textarea)\b((?:[^>=]|=(?!>))*)(?:/>|>)?", line):
                    tag, attrs = m.group(1), m.group(2)
                    if not m.group(0).endswith(">"):
                        chunk = "\n".join(lines[idx - 1 : min(idx + 15, len(lines))])
                        mm = re.search(rf"<{tag}\b([\s\S]*?)(?:/>|(?<!=)>)", chunk)
                        attrs = mm.group(1) if mm else attrs
                    if re.search(r'type\s*=\s*["\'](hidden|submit|button|reset)["\']', attrs):
                        continue
                    if re.search(r"aria-label|aria-labelledby", attrs):
                        continue
                    id_m = re.search(r'\bid\s*=\s*["\']([^"\']+)["\']', attrs)
                    if id_m and id_m.group(1) in html_fors:
                        continue
                    window_before = "\n".join(lines[max(0, idx - 8) : idx])
                    if window_before.rfind("<label") > window_before.rfind("</label>"):
                        continue
                    if "<label" in line[: m.start()] and "</label>" not in line[line[: m.start()].rfind("<label") : m.start()]:
                        continue
                    unlabeled.append(f"{path.relative_to(REPO_ROOT)}:{idx}: {line.strip()[:80]}")
        self.assertEqual(unlabeled, [], "Unlabeled public form controls found:\n" + "\n".join(unlabeled))

    def test_custom_dialogs_have_label_and_escape_handling(self):
        """Every custom role='dialog' in web/src/ must have an accessible name and Escape handling."""
        missing = []
        for path in sorted(SRC_DIR.rglob("*.jsx")):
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
        nginx_conf = (WEB_DIR / "nginx.conf").read_text(encoding="utf-8")
        self.assertRegex(
            nginx_conf,
            r"location\s+~\s+\^/\([^)]*\bgallery\b[^)]*\)",
            "web/nginx.conf must route /gallery to index.html",
        )
        css = (WEB_DIR / "app.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"details\s*>\s*summary\s*\{[^}]*min-height:\s*24px")
        self.assertRegex(css, r"\.link-btn\s*\{[^}]*min-height:\s*24px")


if __name__ == "__main__":
    unittest.main()
