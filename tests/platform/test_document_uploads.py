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

"""Document uploads."""

from __future__ import annotations

import asyncio
import io
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from app.modules.agendas.helpers import validate_media
from fastapi import HTTPException


class _FakeUpload:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._buf = io.BytesIO(data)

    async def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

def _make_png_bytes() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color=(10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


class DocumentUploadsTests(unittest.TestCase):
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

    def test_validate_document_upload_allows_valid_types_and_rejects_spoofs(self) -> None:
        from app.storage import ALLOWED_PERMIT_DOCUMENT_EXTS, ALLOWED_RECORDS_DOCUMENT_EXTS, validate_document_upload

        self.assertEqual(
            validate_document_upload("site_plan.pdf", b"%PDF-1.7\n1 0 obj\n"),
            "application/pdf",
        )
        self.assertEqual(
            validate_document_upload("photo.png", b"\x89PNG\r\n\x1a\n\x00\x00"),
            "image/png",
        )
        self.assertEqual(
            validate_document_upload("photo.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF"),
            "image/jpeg",
        )
        self.assertEqual(
            validate_document_upload("anim.gif", b"GIF89a\x01\x00"),
            "image/gif",
        )
        self.assertEqual(
            validate_document_upload("photo.webp", b"RIFF\x24\x00\x00\x00WEBP"),
            "image/webp",
        )
        # The shortest start that can name a HEIC image.
        self.assertEqual(validate_document_upload("photo.heic", b"\x00\x00\x00\x18ftypheic"), "image/heic")
        with self.assertRaises(HTTPException):
            validate_document_upload("photo.heic", b"\x00\x00\x00\x18ftyphei")
        self.assertEqual(
            validate_document_upload("report.docx", b"PK\x03\x04\x14\x00\x00\x00"),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertEqual(
            validate_document_upload("legacy.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
            "application/msword",
        )
        self.assertEqual(
            validate_document_upload("notes.txt", b"Inspection passed on 2026-05-01.\n"),
            "text/plain",
        )
        self.assertEqual(
            validate_document_upload(
                "survey.dwg", b"AC1032\x00\x00", allowed_exts=ALLOWED_PERMIT_DOCUMENT_EXTS
            ),
            "application/acad",
        )
        self.assertEqual(
            validate_document_upload(
                "survey.dxf", b"0\nSECTION\n2\nHEADER\n", allowed_exts=ALLOWED_PERMIT_DOCUMENT_EXTS
            ),
            "application/dxf",
        )
        for archive in (b"PK\x03\x04\x14\x00", b"PK\x05\x06" + b"\x00" * 18):  # the second has no files in it
            self.assertEqual(
                validate_document_upload("records.zip", archive, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS),
                "application/zip",
            )

        # Disallowed extensions
        for bad_name, payload in (
            ("xss.html", b"<html><body>hi</body></html>"),
            ("vector.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
            ("payload.js", b"alert(1)"),
            ("run.sh", b"#!/bin/sh\nid\n"),
            ("survey.dwg", b"AC1032\x00\x00"),  # not allowed in default complaint set
        ):
            with self.assertRaises(HTTPException) as ctx:
                validate_document_upload(bad_name, payload)
            self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for {bad_name}")

        # Magic-byte mismatches & active HTML in text
        for spoof_name, payload in (
            ("fake.pdf", b"<html><script>alert(1)</script></html>"),
            ("fake.png", b"%PDF-1.7\n"),
            ("fake.gif", b"%PDF-1.7\n"),
            ("fake.zip", b"%PDF-1.7\n"),
            ("fake.docx", b"not a zip file"),
            ("fake.txt", b"<script>alert(1)</script>"),
            ("binary.txt", b"hello\x00world"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                validate_document_upload(spoof_name, payload, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)
            self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for {spoof_name}")

    def test_orphan_cleanup_on_db_failure_across_upload_endpoints(self):  # noqa: C901
        from app.modules.records import files as record_files, request_routes
        from app.modules.communications.notices import attachments as notice_files, routes as notice_routes
        from app.site_settings import images
        from app.modules.communications.blog import pictures as blog_pictures, routes as blog_routes
        from app.modules.permits import documents as permit_docs
        from fastapi import HTTPException

        # 1. permit document upload DB failure -> cleans up obj_key
        class _FailPermitConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                if "INSERT INTO permit_documents" in str(q):
                    raise RuntimeError("db boom")
                return MagicMock()

        @contextmanager
        def _pool_of(conn):
            yield conn

        removed_perm = []
        perm_storage = MagicMock()
        perm_storage.remove_object.side_effect = lambda bkt, key: removed_perm.append(key)
        with patch.object(permit_docs, "require_not_demo_mode"), patch.object(
            permit_docs, "get_permit_or_404", return_value={"id": 5, "status": "submitted", "applicant_user_id": 1}
        ), patch.object(permit_docs, "check_permit_access"), patch.object(
            permit_docs.pool, "connection", side_effect=lambda: _pool_of(_FailPermitConn())
        ), patch.object(permit_docs, "document_storage", return_value=perm_storage), patch.object(
            permit_docs, "document_bucket", return_value="bkt"
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(
                    permit_docs.upload_permit_document(
                        permit_id=5,
                        request=MagicMock(),
                        file=_FakeUpload("plan.pdf", b"%PDF-1.4\n%%EOF"),
                        doc_category="Plans",
                        title="Plans",
                        inspection_id=None,
                        revision_round=1,
                        user={"id": 1, "username": "admin", "permissions": ["*"]},
                    )
                )
        self.assertEqual(len(removed_perm), 1)

        # 2. blog category image deleted concurrently before FOR UPDATE -> 404 + cleans up obj_key
        class _VanishedBlogConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                if "FOR UPDATE" in str(q):
                    res.fetchone.return_value = None
                else:
                    res.fetchone.return_value = ("old/key.png",)
                return res

        removed_blog = []
        blog_storage = MagicMock()
        blog_storage.remove_object.side_effect = lambda bkt, key: removed_blog.append(key)
        with patch.object(blog_routes, "require_not_demo_mode"), patch.object(
            blog_pictures.pool, "connection", side_effect=lambda: _pool_of(_VanishedBlogConn())
        ), patch.object(blog_pictures, "document_storage", return_value=blog_storage), patch.object(
            blog_pictures, "document_bucket", return_value="bkt"
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    blog_routes.upload_category_image(
                        category_id=7,
                        file=_FakeUpload("banner.png", _make_png_bytes()),
                        user={"username": "admin"},
                    )
                )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(len(removed_blog), 1)

        # 3. FOIA fulfillment upload DB error -> cleans up obj_key
        class _FailFoiaConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                if "FOR UPDATE" in str(q):
                    raise RuntimeError("foia db boom")
                res = MagicMock()
                res.fetchone.return_value = ("old/foia.pdf",)
                return res

        removed_foia = []
        foia_storage = MagicMock()
        foia_storage.remove_object.side_effect = lambda bkt, key: removed_foia.append(key)
        with patch.object(request_routes, "require_not_demo_mode"), patch.object(
            record_files.pool, "connection", side_effect=lambda: _pool_of(_FailFoiaConn())
        ), patch.object(record_files, "document_storage", return_value=foia_storage), patch.object(
            record_files, "document_bucket", return_value="bkt"
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(
                    request_routes.upload_foia_fulfillment_file(
                        req_id=3,
                        file=_FakeUpload("resp.pdf", b"%PDF-1.4\n%%EOF"),
                        user={"username": "admin"},
                    )
                )
        self.assertEqual(len(removed_foia), 1)

        # 4. notice attachment deleted concurrently before FOR UPDATE -> 404 + cleans up obj_key
        class _VanishedNoticeConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                if "FOR UPDATE" in str(q):
                    res.fetchone.return_value = None
                else:
                    res.fetchone.return_value = ("old/notice.pdf",)
                return res

        removed_notice = []
        notice_storage = MagicMock()
        notice_storage.remove_object.side_effect = lambda bkt, key: removed_notice.append(key)
        with patch.object(notice_routes, "require_not_demo_mode"), patch.object(
            notice_files.pool, "connection", side_effect=lambda: _pool_of(_VanishedNoticeConn())
        ), patch.object(notice_files, "document_storage", return_value=notice_storage), patch.object(
            notice_files, "document_bucket", return_value="bkt"
        ), patch("app.pdf_accessibility.companions.enforce_pdf_upload_policy"):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    notice_routes.upload_notice_attachment(
                        notice_id=9,
                        file=_FakeUpload("notice.pdf", b"%PDF-1.4\n%%EOF"),
                        user={"username": "admin"},
                    )
                )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(len(removed_notice), 1)

        # 5. agenda logo upload DB error -> cleans up new_key
        class _FailPrefConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                raise RuntimeError("pref db boom")

        removed_logo = []
        logo_storage = MagicMock()
        logo_storage.remove_object.side_effect = lambda bkt, key: removed_logo.append(key)
        with patch.object(images, "require_not_demo_mode"), patch.object(
            images.pool, "connection", side_effect=lambda: _pool_of(_FailPrefConn())
        ), patch.object(images, "document_storage", return_value=logo_storage), patch.object(
            images, "document_bucket", return_value="bkt"
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(
                    images.upload_preferences_logo(
                        file=_FakeUpload("logo.png", _make_png_bytes()),
                        _={"username": "admin"},
                    )
                )
        self.assertEqual(len(removed_logo), 1)

    def test_validate_media(self):
        self.assertEqual(validate_media("https://youtube.com/watch?v=1", ""), ("https://youtube.com/watch?v=1", "video"))
        self.assertEqual(validate_media("https://example.org/a.mp3", "audio"), ("https://example.org/a.mp3", "audio"))
        self.assertEqual(validate_media("", None), ("", ""))
        with self.assertRaises(HTTPException) as ctx:
            validate_media("ftp://example.org/file.mp4", "video")
        self.assertEqual(ctx.exception.status_code, 400)
