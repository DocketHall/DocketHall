"""Regression tests for Round 9 security review fixes."""
import ast
import importlib.util
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None


class SecurityAuditRound9StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 9 security hardening."""

    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_no_unbounded_async_file_read_in_api(self):
        """Every `await *.read()` in api/app must pass an explicit byte limit."""
        offenders: list[str] = []
        for py_file in sorted((API_DIR / "app").rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Await) and isinstance(node.value, ast.Call):
                    func = node.value.func
                    if (
                        isinstance(func, ast.Attribute)
                        and func.attr == "read"
                        and not node.value.args
                        and not node.value.keywords
                    ):
                        rel = py_file.relative_to(REPO_ROOT)
                        offenders.append(f"{rel}:{node.lineno}")
        self.assertEqual(offenders, [], f"Found unbounded await *.read() calls: {offenders}")

    def test_demo_mode_guards_on_admin_integration_and_bulk_email_routes(self):
        """Integration mutations and bulk email senders must enforce require_not_demo_mode."""
        expected_guards = {
            "api/app/integrations.py": [
                "def update_google_cloud_config",
                "def delete_google_cloud_config",
                "def update_email_config",
                "def test_email_config",
                "def delete_email_config",
                "def update_print_mail_config",
                "def delete_print_mail_config",
            ],
            "api/app/payments/stripe_routes.py": ["def update_stripe_config"],
            "api/app/sso.py": ["def update_o365_config", "def delete_o365_config"],
            "api/app/payments/bills.py": ["def import_bills_csv"],
            "api/app/subscriptions.py": ["def send_email_bulletin"],
        }
        for rel_path, fn_names in expected_guards.items():
            src = self._read(rel_path)
            tree = ast.parse(src, filename=rel_path)
            funcs = {
                node.name: node
                for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            for sig in fn_names:
                name = sig.split()[-1]
                self.assertIn(name, funcs, f"{name} missing in {rel_path}")
                fn_src = ast.get_source_segment(src, funcs[name]) or ""
                self.assertIn(
                    "require_not_demo_mode(",
                    fn_src,
                    f"{rel_path}:{name} must call require_not_demo_mode()",
                )

    def test_inline_downloads_use_safe_inline_media_type(self):
        """Inline file download handlers must verify magic bytes via safe_inline_media_type."""
        targets = [
            "api/app/records.py",
            "api/app/permits/documents.py",
            "api/app/permits/imports_and_contractors.py",
            "api/app/complaints/enforcement.py",
        ]
        for rel_path in targets:
            src = self._read(rel_path)
            self.assertIn(
                "safe_inline_media_type(",
                src,
                f"{rel_path} must use safe_inline_media_type() for inline responses",
            )

    def test_authenticated_and_sensitive_responses_set_private_no_store(self):
        """Authenticated middleware and sensitive export/PDF routes must send private, no-store."""
        main_src = self._read("api/app/main.py")
        self.assertIn("auth.SESSION_COOKIE", main_src)
        self.assertIn("private, no-store", main_src)

        for rel_path in [
            "api/app/backup/archive.py",
            "api/app/backup/offsite_and_demo.py",
            "api/app/forms.py",
            "api/app/records.py",
            "api/app/utilities.py",
            "api/app/permits/documents.py",
            "api/app/permits/imports_and_contractors.py",
            "api/app/complaints/enforcement.py",
        ]:
            src = self._read(rel_path)
            self.assertIn(
                "private, no-store",
                src,
                f"{rel_path} must set Cache-Control: private, no-store on sensitive downloads",
            )

    def test_backup_import_uses_bounded_zip_reads(self):
        """Backup import must not call unbounded zf.read()."""
        src = self._read("api/app/backup/archive.py")
        self.assertNotIn("zf.read(", src)
        self.assertIn("_read_zip_member_bounded(", src)
        self.assertIn("MAX_IMPORT_DECOMPRESSED_BYTES", src)

    def test_stripe_verify_checkout_validates_currency(self):
        """verify_checkout_session must validate currency alongside amount."""
        src = self._read("api/app/payments/stripe_routes.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "verify_checkout_session"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("expected_currency", fn_src)

    def test_bills_csv_import_caps_rows_and_email_fanout(self):
        """import_bills_csv must enforce byte, row, and email fanout limits."""
        src = self._read("api/app/payments/bills.py")
        self.assertIn("MAX_BILLS_CSV_BYTES", src)
        self.assertIn("MAX_BILLS_CSV_ROWS", src)
        self.assertIn("MAX_BILLS_CSV_EMAILS", src)

    def test_error_responses_do_not_leak_raw_exception_strings(self):
        """AI assistant, utility mail batch, and GitHub update check must sanitize errors."""
        ai_src = self._read("api/app/ai_assistant/routes.py")
        self.assertNotIn("str(exc)", ai_src)
        util_src = self._read("api/app/utilities.py")
        self.assertNotIn('f"Print & Mail failed: {exc}"', util_src)
        upd_src = self._read("api/app/updates.py")
        self.assertIn("Unable to reach GitHub API", upd_src)


class SecurityAuditRound9StdlibTests(unittest.TestCase):
    """Stdlib-only unit tests that run even without FastAPI installed."""

    def test_safe_inline_media_type_valid_and_spoofed_bytes(self):
        from app.storage import safe_inline_media_type

        self.assertEqual(
            safe_inline_media_type(b"%PDF-1.7\n1 0 obj\n", "application/pdf"),
            ("application/pdf", "inline"),
        )
        self.assertEqual(
            safe_inline_media_type(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16, "image/png"),
            ("image/png", "inline"),
        )
        self.assertEqual(
            safe_inline_media_type(b"\xff\xd8\xff\xe0" + b"\x00" * 16, "image/jpeg"),
            ("image/jpeg", "inline"),
        )
        self.assertEqual(
            safe_inline_media_type(b"GIF89a" + b"\x00" * 10, "image/gif"),
            ("image/gif", "inline"),
        )
        self.assertEqual(
            safe_inline_media_type(b"RIFF\x10\x00\x00\x00WEBPVP8 ", "image/webp"),
            ("image/webp", "inline"),
        )
        self.assertEqual(
            safe_inline_media_type(b"Plain municipal notice text\n", "text/plain"),
            ("text/plain; charset=utf-8", "inline"),
        )
        # Non-matching magic bytes or markup in text/plain must fall back to attachment
        self.assertEqual(
            safe_inline_media_type(b"not a pdf document", "application/pdf"),
            ("application/octet-stream", "attachment"),
        )
        self.assertEqual(
            safe_inline_media_type(b"not a png image", "image/png"),
            ("application/octet-stream", "attachment"),
        )
        markup_bytes = b"<?" + b"xml version='1.0'?>"
        self.assertEqual(
            safe_inline_media_type(markup_bytes, "text/plain"),
            ("application/octet-stream", "attachment"),
        )
        self.assertEqual(
            safe_inline_media_type(b"abc\x00def", "text/plain"),
            ("application/octet-stream", "attachment"),
        )
        self.assertEqual(
            safe_inline_media_type(b"binary data", "application/octet-stream"),
            ("application/octet-stream", "attachment"),
        )


@unittest.skipUnless(_HAS_FASTAPI, "Requires FastAPI runtime environment")
class SecurityAuditRound9RuntimeTests(unittest.TestCase):
    """Runtime unit tests executed in CI (with FastAPI/cryptography installed)."""

    def test_private_smtp_host_blocks_loopback_link_local_and_dns_rebinding(self):
        import os
        import socket
        from unittest import mock
        from app import integrations

        with mock.patch.dict(os.environ, {"ALLOW_PRIVATE_SMTP_HOST": "true"}):
            # RFC1918 relay host is permitted when ALLOW_PRIVATE_SMTP_HOST=true
            self.assertEqual(
                integrations._validate_smtp_host("10.20.30.40", resolve_dns=False),
                "10.20.30.40",
            )
            # Loopback, localhost subdomains, and link-local addresses must be rejected
            blocked_hosts = [
                "localhost",
                "relay.localhost",
                "127.0.0.1",
                "0.0.0.0",
                ".".join(["169", "254", "1", "1"]),
                "::1",
            ]
            for bad in blocked_hosts:
                with self.assertRaises(ValueError, msg=f"Expected rejection for {bad}"):
                    integrations._validate_smtp_host(bad, resolve_dns=False)

            # DNS resolution to loopback must be rejected even when private relays are enabled
            fake_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
            with mock.patch.object(socket, "getaddrinfo", return_value=fake_addr):
                with self.assertRaises(ValueError):
                    integrations._validate_smtp_host("smtp.internal.example", resolve_dns=True)

            # DNS resolution to RFC1918 relay is permitted
            ok_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.25", 0))]
            with mock.patch.object(socket, "getaddrinfo", return_value=ok_addr):
                self.assertEqual(
                    integrations._validate_smtp_host("smtp.internal.example", resolve_dns=True),
                    "smtp.internal.example",
                )

    def test_bounded_zip_helpers_reject_oversized_decompressed_members(self):
        import io
        import zipfile
        from fastapi import HTTPException
        from app.backup.archive import _read_zip_member_bounded, _sha256_zip_member

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("small.txt", b"hello")
            zf.writestr("large.txt", b"A" * 2048)
        buf.seek(0)

        with zipfile.ZipFile(buf, "r") as zf:
            self.assertEqual(_read_zip_member_bounded(zf, "small.txt", 1024), b"hello")
            digest, size = _sha256_zip_member(zf, "small.txt", max_bytes=1024)
            self.assertEqual(size, 5)
            self.assertEqual(len(digest), 64)

            with self.assertRaises(HTTPException) as ctx1:
                _read_zip_member_bounded(zf, "large.txt", 1024)
            self.assertEqual(ctx1.exception.status_code, 413)

            with self.assertRaises(HTTPException) as ctx2:
                _sha256_zip_member(zf, "large.txt", max_bytes=1024)
            self.assertEqual(ctx2.exception.status_code, 413)

    def test_o365_domain_tenant_resolution_extracts_guid(self):
        import io
        import json
        from unittest import mock
        from app import sso

        expected_guid = "11111111-2222-3333-4444-555555555555"
        payload = json.dumps({
            "issuer": f"https://login.microsoftonline.com/{expected_guid}/v2.0"
        }).encode("utf-8")

        class _Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch("urllib.request.urlopen", return_value=_Resp(payload)):
            self.assertEqual(sso._resolve_o365_tenant_guid("contoso.onmicrosoft.com"), expected_guid)

        # Direct GUID returns normalized lowercase without network call
        self.assertEqual(sso._resolve_o365_tenant_guid(expected_guid.upper()), expected_guid)

    def test_fetch_github_commits_sanitizes_network_errors(self):
        from unittest import mock
        from app import updates

        with mock.patch("urllib.request.urlopen", side_effect=OSError("internal-proxy-secret.local:3128 refused")):
            commits, err = updates._fetch_github_commits("example/repo")
        self.assertEqual(commits, [])
        self.assertEqual(err, "Unable to reach GitHub API")
        self.assertNotIn("internal-proxy-secret", err)


if __name__ == "__main__":
    unittest.main()
