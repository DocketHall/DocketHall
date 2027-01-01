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

"""Network safety."""

from __future__ import annotations

import socket
import unittest
import urllib.error
from unittest import mock


class NetworkSafetyTests(unittest.TestCase):
    def test_ssrf_safe_redirect_handler_blocks_non_public_targets(self):
        from app.other_sites.external_search import _SSRFSafeRedirectHandler

        handler = _SSRFSafeRedirectHandler(allowed_hosts={"example.gov"}, max_redirects=2)
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, "http://localhost/internal")
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, "http://host.internal/path")

        no_redir = _SSRFSafeRedirectHandler(max_redirects=0)
        with self.assertRaises(ValueError):
            no_redir.redirect_request(None, None, 302, "Found", {}, "https://example.com/")

    def test_is_public_ip_rejects_ipv4_mapped_and_non_global_ips(self):
        from app.other_sites.external_search import _is_public_ip

        for bad in (
            "::ffff:127.0.0.1",
            "::ffff:10.0.0.1",
            "::ffff:192.168.1.5",
            "100.64.0.1",
            "127.0.0.1",
            "0.0.0.0",
            "::1",
            "fe80::1",
        ):
            self.assertFalse(_is_public_ip(bad), f"Expected _is_public_ip({bad!r}) to be False")

        for good in ("93.184.216.34", "1.1.1.1", "2606:2800:220:1:248:1893:25c8:1946"):
            self.assertTrue(_is_public_ip(good), f"Expected _is_public_ip({good!r}) to be True")

    def test_ssrf_safe_urlopen_pins_validated_ip(self):
        """ssrf_safe_urlopen must connect strictly to the validated IP without re-resolving DNS."""
        from app.other_sites.external_search import ssrf_safe_urlopen

        dns_calls = 0

        def fake_getaddrinfo(host, port, *args, **kwargs):
            nonlocal dns_calls
            dns_calls += 1
            if dns_calls == 1:
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]

        connected_targets: list[tuple[str, int]] = []

        def fake_create_connection(address, *args, **kwargs):
            connected_targets.append(address)
            raise OSError("stop-after-capture")

        with mock.patch("app.other_sites.external_search.socket.getaddrinfo", side_effect=fake_getaddrinfo), mock.patch(
            "app.other_sites.external_search.socket.create_connection", side_effect=fake_create_connection
        ):
            with self.assertRaises((OSError, urllib.error.URLError)):
                ssrf_safe_urlopen("http://example.org/hook", timeout=2, max_redirects=0)

        self.assertEqual(dns_calls, 1)
        self.assertEqual(connected_targets, [("93.184.216.34", 80)])

    def test_validate_public_url_rejects_embedded_credentials(self):
        from app.other_sites.external_search import validate_public_url

        scheme = "https://"
        host = "93.184.216.34"
        for userinfo in ("user:pass@", "user@", ":secret@"):
            bad = f"{scheme}{userinfo}{host}/path"
            with self.assertRaises(ValueError, msg=f"Should reject embedded credentials in {bad}"):
                validate_public_url(bad, resolve_dns=False)

        ok = f"{scheme}{host}/ok"
        self.assertEqual(validate_public_url(ok, resolve_dns=False), ok)

    def test_is_public_ip_rejects_nat64_sixtofour_and_teredo_private_ips(self):
        from app.other_sites.external_search import _is_public_ip

        # NAT64 well-known prefix (64:ff9b::127.0.0.1)
        self.assertFalse(_is_public_ip("fec0::1"))
        self.assertFalse(_is_public_ip("64:ff9b::7f00:1"))
        # 6to4 embedding 127.0.0.1 (2002:7f00:0001::1)
        self.assertFalse(_is_public_ip("2002:7f00:1::1"))
        # 6to4 embedding 10.0.0.1 (2002:0a00:0001::1)
        self.assertFalse(_is_public_ip("2002:a00:1::1"))
        # Teredo embedding private server/client
        self.assertFalse(_is_public_ip("2001:0:0a00:0001::1"))
        # Public 6to4 embedding 8.8.8.8 (2002:0808:0808::1)
        self.assertTrue(_is_public_ip("2002:808:808::1"))

    def test_validate_public_url_blocks_trailing_dot_and_preserves_query(self):
        from app.other_sites.external_search import validate_public_url

        for bad in ("http://localhost./api", "https://metadata.google.internal./", "https://foo.local./"):
            with self.assertRaises(ValueError):
                validate_public_url(bad, resolve_dns=False)

        self.assertEqual(
            validate_public_url("https://hooks.example.com/hook?token=abc123#frag", resolve_dns=False),
            "https://hooks.example.com/hook?token=abc123",
        )
