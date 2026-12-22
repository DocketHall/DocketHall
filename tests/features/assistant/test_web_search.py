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

"""Web search."""

from __future__ import annotations

import unittest

from app.external_search import extract_excerpt, html_to_text, normalize_external_urls, validate_public_url


class WebSearchTests(unittest.TestCase):
    def test_validate_blocks_private_and_local_targets(self):
        for bad in (
            "http://localhost/admin",
            "http://127.0.0.1:8080/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/",
            "http://192.168.1.1/",
            "ftp://example.com/file",
            "http://myservice.internal/",
        ):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for {bad}"):
                validate_public_url(bad, resolve_dns=False)

    def test_normalize_deduplicates_and_prepends_https(self):
        urls = normalize_external_urls(
            ["example.gov", "https://example.gov", "https://cityofoakridge.com/", ""],
            resolve_dns=False,
        )
        self.assertEqual(urls, ["https://example.gov/", "https://cityofoakridge.com/"])

    def test_html_to_text_and_excerpt(self):
        raw = "<html><head><title>City Hall Hours</title><script>var x=1;</script></head><body><h1>Hours</h1><p>City Hall is open Monday through Friday 8 AM to 4 PM.</p></body></html>"
        title, text = html_to_text(raw)
        self.assertEqual(title, "City Hall Hours")
        self.assertNotIn("var x=1", text)
        excerpt = extract_excerpt(text, ["Friday"])
        self.assertIn("Monday through Friday", excerpt)
