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

"""Regression tests for Round 46 security hardening."""

import ast
import asyncio
import io
import pathlib
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    _HAS_API_DEPS = True
except Exception:
    _HAS_API_DEPS = False


def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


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


class TestRound46EmailUniqueness(unittest.TestCase):
    def test_schema_has_case_insensitive_unique_email_index(self):
        auth_src = (REPO_ROOT / "api/app/auth.py").read_text(encoding="utf-8")
        self.assertIn(
            "CREATE UNIQUE INDEX IF NOT EXISTS users_lower_email_uniq ON users (LOWER(email)) WHERE email <> '';",
            auth_src,
        )

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_unique_violation_maps_to_409_in_auth_users_and_profile(self):
        from fastapi import HTTPException, Response
        from psycopg.errors import UniqueViolation
        from app import auth, my_account, users

        class _EmailDupConn:
            def __init__(self, exc):
                self._exc = exc
                self._calls = 0

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                self._calls += 1
                s = str(q)
                res = MagicMock()
                if "SELECT id, role, email FROM users WHERE id = %s FOR UPDATE" in s:
                    res.fetchone.return_value = (2, "applicant", "old@example.com")
                    return res
                if "SELECT 1 FROM users WHERE LOWER(email)" in s:
                    res.fetchone.return_value = None
                    return res
                if "INSERT INTO users" in s or "UPDATE users SET" in s:
                    raise self._exc
                res.fetchone.return_value = None
                return res

        @contextmanager
        def _fake_pool(conn):
            yield conn

        email_exc = UniqueViolation('duplicate key value violates unique constraint "users_lower_email_uniq"')
        uname_exc = UniqueViolation('duplicate key value violates unique constraint "users_username_key"')

        with patch.object(auth.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))):
            with self.assertRaises(HTTPException) as ctx:
                auth.register(
                    auth.RegisterIn(username="alice", password="password123", email="dup@example.com"),
                    Response(),
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already registered")

        with patch.object(auth.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(uname_exc))):
            with self.assertRaises(HTTPException) as ctx:
                auth.register(
                    auth.RegisterIn(username="alice", password="password123", email="ok@example.com"),
                    Response(),
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Username is already taken")

        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.create_user(
                    users.CreateUserIn(username="bob", role="applicant", email="dup@example.com"),
                    {"id": 1, "username": "admin"},
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already registered")

        with patch.object(users, "require_not_demo_mode"), patch.object(
            users.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))
        ):
            with self.assertRaises(HTTPException) as ctx:
                users.update_user(
                    2,
                    users.UpdateUserIn(email="dup@example.com"),
                    {"id": 1, "username": "admin"},
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already registered")

        with patch.object(my_account, "require_not_demo_mode"), patch.object(
            my_account.pool, "connection", side_effect=lambda: _fake_pool(_EmailDupConn(email_exc))
        ):
            with self.assertRaises(HTTPException) as ctx:
                my_account.update_my_profile(
                    my_account.ProfileUpdateIn(email="dup@example.com"),
                    {"id": 2, "username": "bob", "role": "applicant"},
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(ctx.exception.detail, "Email address is already in use")


class TestRound46UploadQuotaAndOrphanCleanup(unittest.TestCase):
    def test_upload_handlers_have_locking_and_orphan_cleanup_static(self):
        comp_src = _func_source("api/app/complaints/enforcement.py", "upload_complaint_document")
        self.assertIn("SELECT id FROM complaints WHERE id = %s FOR UPDATE", comp_src)
        self.assertIn("MAX_PUBLIC_COMPLAINT_DOCS", comp_src)
        self.assertIn("_remove_storage_objects([object_key])", comp_src)

        for rel_path, fn_name, table in (
            ("api/app/blog/routes.py", "upload_category_image", "blog_categories"),
            ("api/app/blog/routes.py", "upload_post_image", "blog_posts"),
            ("api/app/records.py", "upload_foia_fulfillment_file", "public_records_requests"),
            ("api/app/notices.py", "upload_notice_attachment", "city_notices"),
            ("api/app/agendas/preferences.py", "upload_preferences_logo", "agenda_preferences"),
            ("api/app/agendas/preferences.py", "upload_preferences_hero", "agenda_preferences"),
        ):
            src = _func_source(rel_path, fn_name)
            self.assertIn("conn.transaction()", src, f"{fn_name} missing conn.transaction()")
            self.assertIn("FOR UPDATE", src, f"{fn_name} missing FOR UPDATE lock on {table}")
            self.assertIn("_remove_storage_objects(", src, f"{fn_name} missing orphan cleanup")

        perm_src = _func_source("api/app/permits/documents.py", "upload_permit_document")
        self.assertIn("conn.transaction()", perm_src)
        self.assertIn("_remove_storage_objects([obj_key])", perm_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_complaint_public_quota_recheck_cleans_up_orphan_on_race(self):
        from fastapi import HTTPException
        from app.complaints import enforcement

        tok = "secret-upload-token"
        tok_hash = enforcement._hash_upload_token(tok)
        call_idx = {"n": 0}

        class _RaceConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                s = str(q)
                res = MagicMock()
                if "upload_token_hash" in s:
                    res.fetchone.return_value = (1, None, True, "CMP-1", tok_hash)
                elif "COUNT(*) FROM complaint_documents" in s:
                    call_idx["n"] += 1
                    # First (pre-upload) check sees 9; locked re-check sees 10 (quota full)
                    res.fetchone.return_value = (9 if call_idx["n"] == 1 else 10,)
                elif "FOR UPDATE" in s:
                    res.fetchone.return_value = (1,)
                else:
                    res.fetchone.return_value = None
                return res

        @contextmanager
        def _fake_pool():
            yield _RaceConn()

        removed = []
        fake_storage = MagicMock()
        with patch.object(enforcement, "require_not_demo_mode"), patch.object(
            enforcement, "current_user", return_value=None
        ), patch.object(enforcement.pool, "connection", side_effect=_fake_pool), patch.object(
            enforcement, "_storage", return_value=fake_storage
        ), patch.object(
            enforcement, "_bucket", return_value="test-bucket"
        ), patch.object(
            enforcement, "_remove_storage_objects", side_effect=lambda keys: removed.extend(keys)
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    enforcement.upload_complaint_document(
                        complaint_id=1,
                        request=MagicMock(),
                        file=_FakeUpload("note.txt", b"hello world"),
                        doc_category="evidence",
                        title="Note",
                        is_confidential=False,
                        upload_token=tok,
                    )
                )
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertEqual(len(removed), 1)
        self.assertIn("complaints/1/", removed[0])

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_orphan_cleanup_on_db_failure_across_upload_endpoints(self):
        from fastapi import HTTPException
        from app import notices, records
        from app.agendas import preferences
        from app.blog import routes as blog_routes
        from app.permits import documents as permit_docs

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
        with patch.object(permit_docs, "require_not_demo_mode"), patch.object(
            permit_docs, "_get_permit_or_404", return_value={"id": 5, "status": "submitted", "applicant_user_id": 1}
        ), patch.object(permit_docs, "_check_permit_access"), patch.object(
            permit_docs.pool, "connection", side_effect=lambda: _pool_of(_FailPermitConn())
        ), patch.object(permit_docs, "_storage", return_value=MagicMock()), patch.object(
            permit_docs, "_bucket", return_value="bkt"
        ), patch.object(
            permit_docs, "_remove_storage_objects", side_effect=lambda keys: removed_perm.extend(keys)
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
        with patch.object(blog_routes, "require_not_demo_mode"), patch.object(
            blog_routes.pool, "connection", side_effect=lambda: _pool_of(_VanishedBlogConn())
        ), patch.object(blog_routes, "_storage", return_value=MagicMock()), patch.object(
            blog_routes, "_bucket", return_value="bkt"
        ), patch.object(
            blog_routes, "_remove_storage_objects", side_effect=lambda keys: removed_blog.extend(keys)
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
        with patch.object(records, "require_not_demo_mode"), patch.object(
            records.pool, "connection", side_effect=lambda: _pool_of(_FailFoiaConn())
        ), patch.object(records, "_storage", return_value=MagicMock()), patch.object(
            records, "_bucket", return_value="bkt"
        ), patch.object(
            records, "_remove_storage_objects", side_effect=lambda keys: removed_foia.extend(keys)
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(
                    records.upload_foia_fulfillment_file(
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
        with patch.object(notices, "require_not_demo_mode"), patch.object(
            notices.pool, "connection", side_effect=lambda: _pool_of(_VanishedNoticeConn())
        ), patch.object(notices, "_storage", return_value=MagicMock()), patch.object(
            notices, "_bucket", return_value="bkt"
        ), patch.object(
            notices, "_remove_storage_objects", side_effect=lambda keys: removed_notice.extend(keys)
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    notices.upload_notice_attachment(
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
        with patch.object(preferences, "require_not_demo_mode"), patch.object(
            preferences.pool, "connection", side_effect=lambda: _pool_of(_FailPrefConn())
        ), patch.object(preferences, "_storage", return_value=MagicMock()), patch.object(
            preferences, "_bucket", return_value="bkt"
        ), patch.object(
            preferences, "_remove_storage_objects", side_effect=lambda keys: removed_logo.extend(keys)
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(
                    preferences.upload_preferences_logo(
                        file=_FakeUpload("logo.png", _make_png_bytes()),
                        _={"username": "admin"},
                    )
                )
        self.assertEqual(len(removed_logo), 1)


class TestRound46AuditLogging(unittest.TestCase):
    def test_mutations_record_audit_static(self):
        for fn, expected_action in (
            ("update_google_cloud_config", "integrations.google_cloud_updated"),
            ("delete_google_cloud_config", "integrations.google_cloud_deleted"),
            ("update_email_config", "integrations.email_updated"),
            ("delete_email_config", "integrations.email_deleted"),
            ("update_print_mail_config", "integrations.print_mail_updated"),
            ("delete_print_mail_config", "integrations.print_mail_deleted"),
            ("update_module_notifications", "integrations.notifications_updated"),
        ):
            src = _func_source("api/app/integrations.py", fn)
            self.assertIn("record_audit(", src, f"{fn} missing record_audit")
            self.assertIn(expected_action, src)

        b_src = _func_source("api/app/backup/archive.py", "update_backup_settings")
        self.assertIn("record_audit(", b_src)
        self.assertIn("backup.settings_updated", b_src)

        s_src = _func_source("api/app/subscriptions.py", "delete_subscriber")
        self.assertIn("record_audit(", s_src)
        self.assertIn("subscription.deleted", s_src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_integrations_backup_and_subscriptions_emit_audit_events(self):
        from app import integrations, subscriptions
        from app.backup import archive

        class _SimpleConn:
            def __init__(self, row=None):
                self._row = row

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = self._row
                return res

        @contextmanager
        def _pool_of(conn):
            yield conn

        audit_calls = []
        with patch.object(integrations, "require_not_demo_mode"), patch.object(
            integrations.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn(None))
        ), patch.object(integrations, "record_audit", side_effect=lambda *a, **kw: audit_calls.append(a)):
            integrations.delete_google_cloud_config({"username": "admin"})
            integrations.delete_email_config({"username": "admin"})
            integrations.delete_print_mail_config({"username": "admin"})
        actions = [c[1] for c in audit_calls]
        self.assertEqual(
            actions,
            [
                "integrations.google_cloud_deleted",
                "integrations.email_deleted",
                "integrations.print_mail_deleted",
            ],
        )

        backup_audits = []
        with patch.object(archive, "require_not_demo_mode"), patch.object(
            archive.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn((7, None)))
        ), patch.object(archive, "record_audit", side_effect=lambda *a, **kw: backup_audits.append(a)):
            archive.update_backup_settings(archive.BackupSettingsIn(reminder_days=7), {"username": "admin"})
        self.assertEqual(len(backup_audits), 1)
        self.assertEqual(backup_audits[0][1], "backup.settings_updated")

        sub_audits = []
        with patch.object(subscriptions, "require_not_demo_mode"), patch.object(
            subscriptions.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn((4, "a@example.com", "agendas")))
        ), patch.object(subscriptions, "record_audit", side_effect=lambda *a, **kw: sub_audits.append(a)):
            subscriptions.delete_subscriber(4, {"username": "clerk"})
        self.assertEqual(len(sub_audits), 1)
        self.assertEqual(sub_audits[0][1], "subscription.deleted")


class TestRound46PublicAiAuditSuppression(unittest.TestCase):
    def test_public_mode_guards_record_audit_static(self):
        src = _func_source("api/app/ai_assistant/routes.py", "_run_ai_command")
        self.assertIn("if not public_mode:", src)
        self.assertIn('record_audit(username, "ai.command"', src)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_public_ai_command_does_not_write_audit_log(self):
        import app.ai_assistant as ai_pkg
        from app.ai_assistant import routes as ai_routes

        class _CityConn:
            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = ("Birchwood",)
                return res

        @contextmanager
        def _fake_pool():
            yield _CityConn()

        fake_resp = {"candidates": [{"content": {"parts": [{"text": "City Hall opens at 8 AM."}]}}]}
        audit_mock = MagicMock()
        with patch.object(ai_routes.pool, "connection", side_effect=_fake_pool), patch.object(
            ai_pkg, "_load_gemini_config", return_value=("fake-key", "gemini-2.5-flash", 5.0)
        ), patch.object(
            ai_routes, "_load_gemini_config", return_value=("fake-key", "gemini-2.5-flash", 5.0)
        ), patch.object(
            ai_routes, "_allowed_tools_for_user", return_value=[{"name": "search_city_code"}]
        ), patch.object(
            ai_routes, "_load_external_search_urls", return_value=[]
        ), patch.object(
            ai_pkg, "_call_gemini", return_value=fake_resp
        ), patch.object(
            ai_routes, "_call_gemini", return_value=fake_resp
        ), patch.object(
            ai_routes, "record_audit", audit_mock
        ):
            ai_routes._run_ai_command("What are hours?", [], {"username": "public"}, public_mode=True)
            audit_mock.assert_not_called()

            ai_routes._run_ai_command("What are hours?", [], {"username": "clerk"}, public_mode=False)
            audit_mock.assert_called_once()


class TestRound46StrictEmailValidation(unittest.TestCase):
    def test_no_legacy_email_regex_remains(self):
        import re

        for rel in (
            "api/app/blog_utils.py",
            "api/app/auth.py",
            "api/app/users.py",
            "api/app/integrations.py",
            "api/app/subscriptions.py",
            "api/app/utilities.py",
            "api/app/my_account.py",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"(?<![A-Z0-9_])_EMAIL_RE\b", src),
                f"Legacy _EMAIL_RE still present in {rel}",
            )

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_delimiter_and_quote_emails_rejected_consistently(self):
        from fastapi import HTTPException, Response
        from app import auth, blog_utils, integrations, subscriptions, users, utilities

        bad_emails = [
            "a@b.com;evil@x.com",
            "a@b.com,evil@x.com",
            "a<x>@b.com",
            'a"b@c.com',
            "a'b@c.com",
            r"a\b@c.com",
        ]
        for bad in bad_emails:
            with self.assertRaises(ValueError):
                blog_utils.validate_comment_input("Jane", bad, "Nice post!")
            with self.assertRaises(HTTPException) as c1:
                users._validate_optional_email(bad)
            self.assertEqual(c1.exception.status_code, 400)
            with self.assertRaises(HTTPException) as c2:
                utilities._validate_optional_email(bad)
            self.assertEqual(c2.exception.status_code, 400)
            with self.assertRaises(HTTPException) as c3:
                subscriptions.subscribe(
                    subscriptions.SubscribeIn(email=bad, topics=["agendas"]),
                    MagicMock(),
                )
            self.assertEqual(c3.exception.status_code, 400)
            with self.assertRaises(HTTPException) as c4:
                auth.register(
                    auth.RegisterIn(username="validuser", password="password123", email=bad),
                    Response(),
                )
            self.assertEqual(c4.exception.status_code, 400)

        # Single-item semicolon/quote/angle-bracket rejected in email list parser too
        for bad in ("a@b.com;evil@x.com", "a<x>@b.com", 'a"b@c.com', "a'b@c.com", r"a\b@c.com"):
            with self.assertRaises(HTTPException) as c5:
                integrations._parse_and_validate_email_list(bad, field_label="Extra")
            self.assertEqual(c5.exception.status_code, 400)


class TestRound46ParentDeletionLocking(unittest.TestCase):
    def test_parent_delete_and_child_upload_locking_static(self):
        del_rec = _func_source("api/app/records.py", "delete_record")
        self.assertIn("conn.transaction()", del_rec)
        self.assertIn("SELECT id FROM repository_documents WHERE id = %s FOR UPDATE", del_rec)

        up_rec = _func_source("api/app/records.py", "upload_record_file")
        self.assertIn("conn.transaction()", up_rec)
        self.assertIn("SELECT id FROM repository_documents WHERE id = %s FOR SHARE", up_rec)
        self.assertIn("_remove_storage_objects([obj_key])", up_rec)

        del_cat = _func_source("api/app/blog/routes.py", "delete_category")
        self.assertIn("conn.transaction()", del_cat)
        self.assertIn("SELECT id, name, image_key FROM blog_categories WHERE id = %s FOR UPDATE", del_cat)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_upload_record_file_cleans_up_when_parent_deleted_before_for_share(self):
        from fastapi import HTTPException
        from app import records

        class _VanishedParentConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                if "FOR SHARE" in str(q):
                    res.fetchone.return_value = None
                return res

        @contextmanager
        def _fake_pool():
            yield _VanishedParentConn()

        removed = []
        with patch.object(records, "require_not_demo_mode"), patch.object(
            records, "_get_record_or_404", return_value={"id": 11}
        ), patch.object(records.pool, "connection", side_effect=_fake_pool), patch.object(
            records, "_storage", return_value=MagicMock()
        ), patch.object(records, "_bucket", return_value="bkt"), patch.object(
            records, "_remove_storage_objects", side_effect=lambda keys: removed.extend(keys)
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    records.upload_record_file(
                        doc_id=11,
                        file=_FakeUpload("doc.pdf", b"%PDF-1.4\n%%EOF"),
                        title="Doc",
                        user={"username": "admin"},
                    )
                )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(len(removed), 1)
        self.assertIn("records/11/", removed[0])


if __name__ == "__main__":
    unittest.main()
