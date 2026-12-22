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

"""Content security policy and layout rules that no component test can see."""

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


def _directives(conf: str) -> dict[str, list[str]]:
    policy = re.search(r'Content-Security-Policy "([^"]+)"', (WEB / conf).read_text(encoding="utf-8")).group(1)
    parts = [p.split() for p in policy.split(";") if p.strip()]
    return {p[0]: p[1:] for p in parts}


def _rule_offset(css: str, selector: str) -> float:
    block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css).group(1)
    assert "position: sticky" in block, selector
    return float(re.search(r"\btop:\s*([\d.]+)rem", block).group(1))


class WebDeliveryRulesTest(unittest.TestCase):
    def test_policy_allows_pdf_previews_and_meeting_audio(self):
        for conf in ("security_headers.conf", "security_headers.demo.conf"):
            with self.subTest(conf=conf):
                policy = _directives(conf)
                self.assertIn("blob:", policy["frame-src"])
                self.assertIn("https:", policy["media-src"])
                self.assertIn("'self'", policy["media-src"])
                # Neither exception may reach scripts, plugins or framing by other sites
                self.assertNotIn("blob:", policy["script-src"])
                self.assertNotIn("https:", policy["script-src"])
                self.assertEqual(policy["object-src"], ["'none'"])
                self.assertEqual(policy["frame-ancestors"], ["'self'"])

    def test_public_document_archive_reaches_the_api(self):
        for conf in ("nginx.conf", "nginx.demo.conf"):
            with self.subTest(conf=conf):
                text = (WEB / conf).read_text(encoding="utf-8")
                self.assertRegex(text, r"location (~ \^/api/\([^)]*\bpdf\b[^)]*\)/|/api/) \{")

    def test_sticky_panels_clear_the_workspace_header(self):
        css = (WEB / "app.css").read_text(encoding="utf-8")
        header = float(re.search(r"scroll-padding-top:\s*([\d.]+)rem", css).group(1))
        for selector in (".code-lib-bulk-bar", ".permit-summary-card"):
            with self.subTest(selector=selector):
                self.assertGreaterEqual(_rule_offset(css, selector), header)

    def test_body_is_not_a_scroll_container(self):
        css = (WEB / "app.css").read_text(encoding="utf-8")
        body = re.search(r"\nbody \{([^}]*)\}", css).group(1)
        self.assertNotRegex(body, r"overflow(-x)?:\s*(hidden|auto|scroll)")


if __name__ == "__main__":
    unittest.main()
