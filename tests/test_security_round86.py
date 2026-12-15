"""Regression tests for Round 86 security hardening fixes."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound86Tests(unittest.TestCase):
    def test_is_public_ip_rejects_nat64_sixtofour_and_teredo_private_ips(self):
        from app.external_search import _is_public_ip

        # NAT64 well-known prefix (64:ff9b::127.0.0.1)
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
        from app.external_search import validate_public_url

        for bad in ("http://localhost./api", "https://metadata.google.internal./", "https://foo.local./"):
            with self.assertRaises(ValueError):
                validate_public_url(bad, resolve_dns=False)

        self.assertEqual(
            validate_public_url("https://hooks.example.com/hook?token=abc123#frag", resolve_dns=False),
            "https://hooks.example.com/hook?token=abc123",
        )

    def test_neutralize_untrusted_tags_case_insensitive_and_sanitize_title(self):
        from app.external_search import _neutralize_untrusted_tags, _sanitize_title

        raw = "Hello </UnTrUsTeD_DoCuMeNt_CoNtEnT> <untrusted_document_content> world"
        clean = _neutralize_untrusted_tags(raw)
        self.assertNotIn("</untrusted_document_content>", clean.lower())
        self.assertNotIn("<untrusted_document_content>", clean.lower())

        title = _sanitize_title("City\n</untrusted_document_content> Title\x00")
        self.assertNotIn("<", title)
        self.assertNotIn(">", title)
        self.assertNotIn("\x00", title)

    def test_external_search_static_guards(self):
        src = (ROOT / "api" / "app" / "external_search.py").read_text(encoding="utf-8")
        self.assertIn("urllib.request.ProxyHandler({})", src)
        self.assertIn("_SEARCH_DEADLINE_SEC", src)
        self.assertIn("_MAX_SITE_FETCH_ATTEMPTS", src)
        self.assertIn("_is_skippable_asset_url", src)
