# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 31 security hardening regression tests."""

from __future__ import annotations

import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))


def _func_block(src: str, def_prefix: str, length: int = 900) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]


class TestRound31SecurityStaticTests(unittest.TestCase):
    """Static guards verifying Round 31 fixes remain in place."""

    def test_contractor_and_records_uploads_validate_document_type(self) -> None:
        contractors = (ROOT / "api" / "app" / "permits" / "imports_and_contractors.py").read_text(
            encoding="utf-8"
        )
        coi_block = _func_block(contractors, "async def _store_contractor_coi_doc(", 900)
        self.assertIn("validate_document_upload(orig_name, data)", coi_block)
        self.assertNotIn("file.content_type", coi_block)

        records = (ROOT / "api" / "app" / "records.py").read_text(encoding="utf-8")
        foia_block = _func_block(records, "async def upload_foia_fulfillment_file(", 1200)
        self.assertIn(
            "validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)",
            foia_block,
        )
        self.assertNotIn("file.content_type", foia_block)

        repo_block = _func_block(records, "async def upload_record_file(", 1200)
        self.assertIn(
            "validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)",
            repo_block,
        )
        self.assertNotIn("file.content_type", repo_block)

    def test_deploy_script_uses_safe_json_and_guards_partial_s3_secrets(self) -> None:
        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertNotIn('printf \'{"identities":[', deploy)
        self.assertIn("json.dumps(", deploy)
        self.assertIn("HAS_S3_ACCESS", deploy)
        self.assertIn("HAS_S3_SECRET", deploy)
        self.assertIn("HAS_S3_CONFIG", deploy)
        self.assertIn("already exist, but ${S3_CONFIG_SECRET} is missing", deploy)

    def test_blog_logo_and_hero_uploads_strip_image_metadata(self) -> None:
        blog = (ROOT / "api" / "app" / "blog" / "routes.py").read_text(encoding="utf-8")
        blog_upload = _func_block(blog, "async def _upload_validated_image(", 650)
        self.assertIn("strip_image_metadata(raw, ext", blog_upload)

        prefs = (ROOT / "api" / "app" / "agendas" / "preferences.py").read_text(encoding="utf-8")
        logo_block = _func_block(prefs, "async def upload_preferences_logo(", 1200)
        self.assertGreaterEqual(logo_block.count("strip_image_metadata("), 2)

        hero_block = _func_block(prefs, "async def upload_preferences_hero(", 1200)
        self.assertGreaterEqual(hero_block.count("strip_image_metadata("), 3)

        gallery = (ROOT / "api" / "app" / "gallery.py").read_text(encoding="utf-8")
        self.assertIn("from .blog_utils import detect_safe_image_type, strip_image_metadata", gallery)

    def test_demo_mode_guards_on_remaining_staff_delete_endpoints(self) -> None:
        checks = [
            (
                ROOT / "api" / "app" / "permits" / "imports_and_contractors.py",
                [
                    "def delete_parcel(",
                    "def delete_contractor(",
                    "def delete_contractor_document(",
                    "def delete_contractor_coi(",
                ],
            ),
            (
                ROOT / "api" / "app" / "records.py",
                [
                    "def delete_foia_request(",
                    "def delete_record(",
                    "def delete_record_file(",
                ],
            ),
            (
                ROOT / "api" / "app" / "blog" / "routes.py",
                [
                    "def delete_category(",
                    "def delete_category_image(",
                    "def delete_post(",
                    "def delete_post_image(",
                    "def delete_comment(",
                ],
            ),
        ]
        for path, funcs in checks:
            src = path.read_text(encoding="utf-8")
            for fn in funcs:
                self.assertIn(
                    "require_not_demo_mode(",
                    _func_block(src, fn, 350),
                    f"Missing require_not_demo_mode in {path.name}:{fn}",
                )

    def test_api_dockerfile_narrows_forwarded_allow_ips(self) -> None:
        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn('ENV FORWARDED_ALLOW_IPS="127.0.0.1,172.16.0.0/12"', dockerfile)
        self.assertNotIn("--forwarded-allow-ips=", dockerfile)
        self.assertNotIn("10.0.0.0/8", dockerfile)
        self.assertNotIn("192.168.0.0/16", dockerfile)


class TestRound31DeployScriptRuntimeTests(unittest.TestCase):
    """Runtime tests for scripts/deploy.sh syntax and S3 secret provisioning."""

    def test_deploy_script_bash_syntax(self) -> None:
        proc = subprocess.run(
            ["bash", "-n", str(ROOT / "scripts" / "deploy.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def _run_deploy_s3_section(
        self,
        *,
        existing_secrets: set[str],
        extra_env: dict[str, str] | None = None,
    ) -> tuple[int, str, str, dict[str, str]]:
        """Execute the S3 secret provisioning block of deploy.sh against a stubbed docker CLI."""
        deploy_text = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        start = deploy_text.index('S3_ACCESS_SECRET="${CIVICDESK_SECRET_PREFIX}s3_access_key"')
        end = deploy_text.index("# 3. Images")
        s3_snippet = deploy_text[start:end]

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = pathlib.Path(tmp) / "secrets"
            out_dir.mkdir()
            for name in existing_secrets:
                (out_dir / name).write_text("existing", encoding="utf-8")

            harness = (
                "set -euo pipefail\n"
                'CIVICDESK_SECRET_PREFIX=""\n'
                "rand() { echo 'RandomKey1234567890123456789012'; }\n"
                "docker() {\n"
                '  if [ "$1" = "secret" ] && [ "$2" = "inspect" ]; then\n'
                f'    [ -f "{out_dir}/$3" ]\n'
                "    return $?\n"
                "  fi\n"
                '  if [ "$1" = "secret" ] && [ "$2" = "create" ]; then\n'
                f'    cat > "{out_dir}/$3"\n'
                "    return 0\n"
                "  fi\n"
                "  return 1\n"
                "}\n"
                "create_secret() {\n"
                '  if docker secret inspect "$1" >/dev/null 2>&1; then\n'
                '    echo "exists $1"\n'
                "  else\n"
                '    printf "%s" "$2" | docker secret create "$1" -\n'
                '    echo "created $1"\n'
                "  fi\n"
                "}\n"
                + s3_snippet
            )
            env = {k: v for k, v in os.environ.items() if k not in ("S3_ACCESS_KEY", "S3_SECRET_KEY")}
            if extra_env:
                env.update(extra_env)
            proc = subprocess.run(
                ["bash", "-c", harness],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            written = {p.name: p.read_text(encoding="utf-8") for p in out_dir.iterdir()}
            return proc.returncode, proc.stdout, proc.stderr, written

    def test_deploy_escapes_special_chars_in_s3_config_json(self) -> None:
        rc, _, stderr, written = self._run_deploy_s3_section(
            existing_secrets=set(),
            extra_env={
                "S3_ACCESS_KEY": 'ak"with\\quote',
                "S3_SECRET_KEY": 'sk"inject}],{"evil":true}',
            },
        )
        self.assertEqual(rc, 0, stderr)
        parsed = json.loads(written["seaweedfs_s3_config"])
        self.assertEqual(len(parsed["identities"]), 1)
        creds = parsed["identities"][0]["credentials"][0]
        self.assertEqual(creds["accessKey"], 'ak"with\\quote')
        self.assertEqual(creds["secretKey"], 'sk"inject}],{"evil":true}')

    def test_deploy_fails_closed_on_partial_s3_secret_state(self) -> None:
        rc, _, stderr, written = self._run_deploy_s3_section(
            existing_secrets={"s3_access_key", "s3_secret_key"},
        )
        self.assertNotEqual(rc, 0)
        self.assertIn("seaweedfs_s3_config is missing", stderr)
        self.assertNotIn("seaweedfs_s3_config", written)


try:
    import fastapi  # noqa: F401
    from fastapi import HTTPException

    _HAS_FASTAPI = True
except Exception:
    HTTPException = Exception  # type: ignore[assignment,misc]
    _HAS_FASTAPI = False

try:
    from PIL import Image as _PILImage  # noqa: F401

    _HAS_PIL = True
except Exception:
    _HAS_PIL = False


@unittest.skipUnless(_HAS_FASTAPI, "FastAPI not installed in host Python")
class TestRound31UploadValidationRuntimeTests(unittest.TestCase):
    """Runtime tests for Round 31 upload validation."""

    def test_records_document_validation_allows_valid_zip_and_rejects_spoofs(self) -> None:
        from app.storage import (
            ALLOWED_DOCUMENT_EXTS,
            ALLOWED_RECORDS_DOCUMENT_EXTS,
            validate_document_upload,
        )

        self.assertEqual(
            validate_document_upload(
                "foia_bundle.zip", b"PK\x03\x04\x14\x00\x00\x00", allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS
            ),
            "application/zip",
        )
        self.assertEqual(
            validate_document_upload(
                "empty.zip", b"PK\x05\x06" + b"\x00" * 18, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS
            ),
            "application/zip",
        )

        # ZIP is rejected for default document set (e.g. contractor COI uploads)
        with self.assertRaises(HTTPException) as ctx_zip_default:
            validate_document_upload(
                "coi.zip", b"PK\x03\x04\x14\x00\x00\x00", allowed_exts=ALLOWED_DOCUMENT_EXTS
            )
        self.assertEqual(ctx_zip_default.exception.status_code, 400)

        # Spoofed ZIP and dangerous file types rejected even for records allowlist
        for bad_name, payload in (
            ("fake.zip", b"<html><script>alert(1)</script></html>"),
            ("evil.html", b"<html><body>xss</body></html>"),
            ("vector.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
            ("installer.exe", b"MZ\x90\x00\x03\x00"),
            ("script.js", b"alert(1)"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                validate_document_upload(
                    bad_name, payload, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS
                )
            self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for {bad_name}")


@unittest.skipUnless(_HAS_PIL, "Pillow not installed in host Python")
class TestRound31ExifStrippingRuntimeTests(unittest.TestCase):
    """Runtime tests verifying EXIF metadata is stripped from uploaded images."""

    def test_strip_image_metadata_removes_jpeg_exif(self) -> None:
        from PIL import Image
        from app.blog_utils import strip_image_metadata

        img = Image.new("RGB", (16, 16), color=(10, 80, 160))
        exif = img.getexif()
        exif[271] = "SecretPhoneMake"  # Make
        exif[305] = "InternalCameraApp"  # Software
        buf = io.BytesIO()
        img.save(buf, format="JPEG", exif=exif.tobytes())
        raw_with_exif = buf.getvalue()
        self.assertIn(b"SecretPhoneMake", raw_with_exif)

        cleaned = strip_image_metadata(raw_with_exif, "jpg")
        self.assertNotIn(b"SecretPhoneMake", cleaned)
        self.assertNotIn(b"InternalCameraApp", cleaned)
        with Image.open(io.BytesIO(cleaned)) as out_img:
            self.assertEqual(len(out_img.getexif()), 0)


if __name__ == "__main__":
    unittest.main()
