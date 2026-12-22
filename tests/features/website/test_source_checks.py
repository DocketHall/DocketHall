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

"""Source checks."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tests.support.paths import REPO

ROOT = REPO

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

REPO_ROOT = REPO

BLOG_UTILS_PY = REPO_ROOT / "api" / "app" / "blog_utils.py"

def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")

PREFERENCES_PY = REPO_ROOT / "api" / "app" / "agendas" / "preferences.py"

ROOT_2 = REPO

ROOT_3 = REPO

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _parse(rel_path: str) -> tuple[str, ast.Module]:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    return src, ast.parse(src, filename=rel_path)

def _get_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _find_calls(node: ast.AST, func_name: str) -> list[ast.Call]:
    calls: list[ast.Call] = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            if isinstance(sub.func, ast.Name) and sub.func.id == func_name:
                calls.append(sub)
            elif isinstance(sub.func, ast.Attribute) and sub.func.attr == func_name:
                calls.append(sub)
    return calls

REPO = REPO

BLOG_PUBLIC_PY = REPO_ROOT / "api" / "app" / "blog" / "public.py"

BLOG_ROUTES_PY = REPO_ROOT / "api" / "app" / "blog" / "routes.py"

def _func_block(src: str, def_prefix: str, length: int = 900) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

REPO_ROOT_2 = REPO

APP_ROOT = REPO_ROOT_2 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

REPO_ROOT_3 = REPO

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
    def test_pdf_remediate_form_fields_bounded(self):
        pdf_src = (API_APP / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(pdf_src.count('title: str = Form("", max_length=240)'), 2)
        self.assertIn('language: str = Form("", max_length=24)', pdf_src)

    def test_directory_url_validation_hardened(self):
        src = (API_APP / "directory.py").read_text(encoding="utf-8")
        self.assertIn("urlparse", src)
        self.assertIn("2048", src)
        self.assertIn("%5c", src)

    def test_strip_image_metadata_enforces_pixel_bounds_and_strict_importerror(self):
        src = BLOG_UTILS_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_IMAGE_PIXELS = 25_000_000", src)
        self.assertIn("MAX_IMAGE_DIMENSION = 10_000", src)

        fn = _func_source(BLOG_UTILS_PY, "strip_image_metadata")
        self.assertIn('raise ValueError("Image sanitization library unavailable")', fn)
        self.assertIn("Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS", fn)
        self.assertIn("MAX_IMAGE_DIMENSION", fn)
        self.assertIn("(w * h) > MAX_IMAGE_PIXELS", fn)

        # Bounds check must occur before ImageOps.exif_transpose decodes pixels
        bounds_idx = fn.index("(w * h) > MAX_IMAGE_PIXELS")
        transpose_idx = fn.index("ImageOps.exif_transpose(img)")
        self.assertLess(bounds_idx, transpose_idx)

    def test_preferences_logo_and_hero_enforce_image_bounds_and_animation_checks(self):
        src = PREFERENCES_PY.read_text(encoding="utf-8")
        self.assertIn("PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS", src)

        for fn_name in ("upload_preferences_logo", "upload_preferences_hero"):
            fn = _func_source(PREFERENCES_PY, fn_name)
            self.assertIn("w > MAX_IMAGE_DIMENSION", fn)
            self.assertIn("(w * h) > MAX_IMAGE_PIXELS", fn)
            self.assertIn('getattr(im, "is_animated", False)', fn)
            self.assertIn("Animated images are not permitted", fn)
            # Bounds check must precede im.verify()
            self.assertLess(fn.index("(w * h) > MAX_IMAGE_PIXELS"), fn.index("im.verify()"))

    def test_global_public_search_checks_codification_ancestor_publication(self):
        search_src = (ROOT_2 / "api" / "app" / "search.py").read_text(encoding="utf-8")
        self.assertIn("WITH RECURSIVE vis AS", search_src)
        self.assertIn("WHERE s.is_published = TRUE AND c.is_published = TRUE AND s.parent_id IS NULL", search_src)
        self.assertIn("NOT (cs.id = ANY(vis.path))", search_src)

    def test_all_pages_record_audit_calls_use_five_arg_signature(self):
        src = (ROOT_2 / "api" / "app" / "pages.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit"
        ]
        self.assertEqual(len(calls), 9)
        for call in calls:
            self.assertGreaterEqual(len(call.args), 5)

    def test_image_uploads_enforce_strict_metadata_stripping(self):
        for rel_path, fn_names in (
            ("api/app/codification/routes.py", ("upload_section_image",)),
            ("api/app/agendas/preferences.py", ("upload_preferences_logo", "upload_preferences_hero")),
        ):
            src = (ROOT_3 / rel_path).read_text(encoding="utf-8")
            tree = ast.parse(src)
            for fn_name in fn_names:
                fn = _find_func(tree, fn_name)
                calls = [
                    node
                    for node in ast.walk(fn)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "strip_image_metadata"
                ]
                self.assertTrue(calls, f"{rel_path}:{fn_name} should call strip_image_metadata")
                for call in calls:
                    strict_kw = [
                        kw for kw in call.keywords
                        if kw.arg == "strict" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                    ]
                    self.assertTrue(strict_kw, f"{rel_path}:{fn_name} must pass strict=True to strip_image_metadata")

    def test_blog_public_comment_cap_lock_and_notification_cooldown(self):
        src, tree = _parse("api/app/blog/public.py")
        fn = _get_func(tree, "submit_public_comment")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("FOR UPDATE OF p", fn_src)
        self.assertIn("_MAX_COMMENTS_PER_POST", fn_src)
        self.assertIn("status_code=429", fn_src)
        self.assertIn("_should_send_blog_comment_notification", fn_src)
        # Ensure send_notification_email is guarded by an If statement using the cooldown helper
        guarded = False
        for node in ast.walk(fn):
            if isinstance(node, ast.If):
                test_src = ast.get_source_segment(src, node.test) or ""
                if "_should_send_blog_comment_notification" in test_src:
                    if _find_calls(node, "send_notification_email"):
                        guarded = True
                        break
        self.assertTrue(guarded, "send_notification_email must be gated by _should_send_blog_comment_notification")

    def test_blog_image_fallback_disposition_and_rss_nosniff(self):
        src, tree = _parse("api/app/blog/public.py")
        img_fn = _get_func(tree, "_serve_blog_image")
        img_src = ast.get_source_segment(src, img_fn) or ""
        self.assertIn('"inline" if detected else "attachment"', img_src)
        self.assertNotIn('f\'inline; filename="', img_src)

        rss_fn = _get_func(tree, "get_blog_rss")
        rss_src = ast.get_source_segment(src, rss_fn) or ""
        self.assertIn("X-Content-Type-Options", rss_src)
        self.assertIn("nosniff", rss_src)

    def test_forms_public_submission_cap_lock_cooldown_and_export_auditing(self):
        src, tree = _parse("api/app/forms.py")
        fn = _get_func(tree, "submit_public_form")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("FOR UPDATE", fn_src)
        self.assertIn("_MAX_SUBMISSIONS_PER_FORM", fn_src)
        self.assertIn("status_code=429", fn_src)
        self.assertIn("_should_send_form_notification", fn_src)
        guarded = False
        for node in ast.walk(fn):
            if isinstance(node, ast.If):
                test_src = ast.get_source_segment(src, node.test) or ""
                if "_should_send_form_notification" in test_src:
                    if _find_calls(node, "send_notification_email"):
                        guarded = True
                        break
        self.assertTrue(guarded, "send_notification_email must be gated by _should_send_form_notification")

        csv_fn = _get_func(tree, "export_submissions_csv")
        self.assertTrue(_find_calls(csv_fn, "record_audit"), "export_submissions_csv must call record_audit")
        pdf_fn = _get_func(tree, "get_submission_pdf")
        self.assertTrue(_find_calls(pdf_fn, "record_audit"), "get_submission_pdf must call record_audit")

    def test_notices_strict_exif_strip_and_response_notification_cooldown(self):
        src, tree = _parse("api/app/notices.py")
        upload_fn = _get_func(tree, "upload_notice_attachment")
        calls = _find_calls(upload_fn, "strip_image_metadata")
        self.assertTrue(calls, "upload_notice_attachment must call strip_image_metadata")
        for call in calls:
            strict_kw = [kw for kw in call.keywords if kw.arg == "strict"]
            self.assertTrue(
                strict_kw and isinstance(strict_kw[0].value, ast.Constant) and strict_kw[0].value.value is True,
                "upload_notice_attachment must pass strict=True to strip_image_metadata",
            )

        resp_fn = _get_func(tree, "submit_notice_response")
        guarded = False
        for node in ast.walk(resp_fn):
            if isinstance(node, ast.If):
                test_src = ast.get_source_segment(src, node.test) or ""
                if "_should_send_notice_response_notification" in test_src:
                    if _find_calls(node, "send_notification_email"):
                        guarded = True
                        break
        self.assertTrue(guarded, "send_notification_email must be gated by _should_send_notice_response_notification")

    def test_gallery_strict_exif_strip_and_fallback_disposition(self):
        src, tree = _parse("api/app/gallery.py")
        upload_fn = _get_func(tree, "upload_photo")
        calls = _find_calls(upload_fn, "_strip_image_metadata")
        self.assertTrue(calls, "upload_photo must call _strip_image_metadata")
        for call in calls:
            strict_kw = [kw for kw in call.keywords if kw.arg == "strict"]
            self.assertTrue(
                strict_kw and isinstance(strict_kw[0].value, ast.Constant) and strict_kw[0].value.value is True,
                "upload_photo must pass strict=True to _strip_image_metadata",
            )

        img_fn = _get_func(tree, "get_photo_image")
        img_src = ast.get_source_segment(src, img_fn) or ""
        self.assertIn('"inline" if detected else "attachment"', img_src)
        self.assertNotIn('f\'inline; filename="', img_src)

    def test_search_downloads_and_share_card_set_nosniff(self) -> None:
        src = (REPO / "api" / "app" / "search.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        by_name = {
            node.name: ast.get_source_segment(src, node) or ""
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        for fn in ("public_performance_dashboard", "public_performance_csv", "public_share_card"):
            self.assertIn("X-Content-Type-Options", by_name[fn], f"{fn} missing X-Content-Type-Options")
            self.assertIn("nosniff", by_name[fn], f"{fn} missing nosniff")

    def test_subscriptions_nosniff_bounded_queue_and_audit_args(self) -> None:
        src = (REPO / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        pages_src = (REPO / "api" / "app" / "confirm_pages.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', pages_src)
        self.assertIn("_SUBSCRIPTION_PENDING_SEM", src)
        self.assertIn("def _submit_subscription_job(", src)
        # Ensure all background submissions go through _submit_subscription_job
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name != "_submit_subscription_job":
                seg = ast.get_source_segment(src, node) or ""
                self.assertNotIn(
                    "_SUBSCRIPTION_EXECUTOR.submit(",
                    seg,
                    f"{node.name} must use _submit_subscription_job instead of raw executor.submit",
                )
            if isinstance(node, ast.FunctionDef) and node.name == "send_email_bulletin":
                for sub in ast.walk(node):
                    if (
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Name)
                        and sub.func.id == "record_audit"
                    ):
                        self.assertEqual(len(sub.args), 5)

    def test_blog_public_card_gate_and_strict_image_strip(self):
        pub_src = BLOG_PUBLIC_PY.read_text(encoding="utf-8")
        self.assertIn('require_public_card_enabled("blog")', pub_src)
        self.assertIn("detect_safe_image_type", pub_src)
        routes_src = BLOG_ROUTES_PY.read_text(encoding="utf-8")
        self.assertIn("strip_image_metadata(", routes_src)

    def test_delete_subscriber_enforces_not_demo_mode(self) -> None:
        src = (ROOT / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        idx = src.index("def delete_subscriber(")
        block = src[idx : idx + 220]
        self.assertIn("require_not_demo_mode(", block)

    def test_public_visibility_predicates_for_forms_and_transparency(self) -> None:
        search_rec = (ROOT / "api" / "app" / "ai_assistant" / "exec_search_records.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("is_public = TRUE AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL})", search_rec)

        search_mod = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        self.assertIn(
            "NOT (auto_unpublish_on_expire = TRUE AND expiration_date <> '' AND expiration_date < {CITY_TODAY_SQL}::text)",
            search_mod,
        )

    def test_blog_logo_and_hero_uploads_strip_image_metadata(self) -> None:
        blog = (ROOT / "api" / "app" / "blog" / "routes.py").read_text(encoding="utf-8")
        blog_upload = _func_block(blog, "async def _upload_validated_image(", 650)
        self.assertIn("strip_image_metadata(raw, ext", blog_upload)

        prefs = (ROOT / "api" / "app" / "agendas" / "preferences.py").read_text(encoding="utf-8")
        logo_block = _func_block(prefs, "async def upload_preferences_logo(", 1800)
        self.assertGreaterEqual(logo_block.count("strip_image_metadata("), 2)

        hero_block = _func_block(prefs, "async def upload_preferences_hero(", 1800)
        self.assertGreaterEqual(hero_block.count("strip_image_metadata("), 1)

        gallery = (ROOT / "api" / "app" / "gallery.py").read_text(encoding="utf-8")
        self.assertIn("from .blog_utils import detect_safe_image_type, strip_image_metadata", gallery)

    def test_bulletin_enforces_topic_policy(self):
        src, tree = _parse_file("subscriptions.py")
        self.assertIn("_TOPIC_BULLETIN_POLICY", src)
        fn_src = ast.get_source_segment(src, _find_func(tree, "send_email_bulletin")) or ""
        self.assertIn("_TOPIC_BULLETIN_POLICY", fn_src)
        self.assertIn("is_module_enabled(", fn_src)
        self.assertIn("has_permission(user,", fn_src)

    def test_bulletin_rate_limit_rule_present(self):
        src, _ = _parse_file("rate_limit.py")
        self.assertIn('("POST", "/api/subscriptions/bulletin",', src)

    def test_blog_uploads_and_pdf_ocr_routes_call_require_not_demo_mode(self):
        blog_src, blog_tree = _parse_file("blog/routes.py")
        for fn_name in ("upload_category_image", "upload_post_image"):
            fn_src = ast.get_source_segment(blog_src, _find_func(blog_tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

        pr_src, pr_tree = _parse_file("pdf_remediate.py")
        for fn_name in ("remediate_uploaded_pdf", "convert_uploaded_pdf_to_html"):
            fn_src = ast.get_source_segment(pr_src, _find_func(pr_tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

        pc_src, pc_tree = _parse_file("pdf_check.py")
        check_src = ast.get_source_segment(pc_src, _find_func(pc_tree, "check_uploaded_pdf")) or ""
        self.assertIn("run_in_threadpool(", check_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE", check_src)

    def test_records_and_gallery_uploads_clean_up_object_on_db_error_static(self):
        rec_src = _func_source_2("api/app/records.py", "upload_record_file")
        self.assertIn("staged_object(", rec_src)

        gal_src = _func_source_2("api/app/gallery.py", "upload_photo")
        self.assertIn("staged_object(", gal_src)

    def test_gallery_and_docs_unique_violation_and_sql_composition(self):
        gallery_src = (ROOT / "api" / "app" / "gallery.py").read_text(encoding="utf-8")
        docs_src = (ROOT / "api" / "app" / "docs.py").read_text(encoding="utf-8")

        self.assertIn("except UniqueViolation:", gallery_src)
        self.assertNotIn("RETURNING {_ALBUM_COLS}", gallery_src)
        self.assertNotIn("RETURNING {_PHOTO_COLS}", gallery_src)
        self.assertNotIn("SELECT {_ALBUM_COLS}", gallery_src)
        self.assertNotIn("SELECT {_PHOTO_COLS}", gallery_src)

        self.assertEqual(docs_src.count("except UniqueViolation as exc:"), 2)

    def test_all_blog_routes_audit_calls_use_five_arg_signature(self):
        import ast

        src = (ROOT_2 / "api" / "app" / "blog" / "routes.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        audit_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit"
        ]
        self.assertEqual(len(audit_calls), 13)
        for call in audit_calls:
            self.assertGreaterEqual(len(call.args), 5)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_markdown_message_blocks_protocol_relative_urls(self):
        """MarkdownMessage.jsx normalizeSafeHref must reject // and backslash URLs."""
        src = self._read("web/src/core/MarkdownMessage.jsx")
        self.assertIn("href.startsWith('//')", src)
        self.assertIn("href.includes('\\\\')", src)

    def test_backup_archive_redacts_subscription_tokens_and_config_secrets(self):
        """Backup export must scrub core_integrations.config secrets and public_subscriptions.token."""
        src = self._read("api/app/backup/archive.py")
        self.assertIn("_strip_secret_config_keys(", src)
        self.assertIn('elif tname == "public_subscriptions":', src)
        self.assertIn('if tname == "public_subscriptions" and c == "token" and not v:', src)

    def test_subscriptions_do_not_overwrite_existing_phone_or_sms(self):
        """Unauthenticated /subscribe must not overwrite an existing subscriber's phone or enable SMS."""
        src = self._read("api/app/subscriptions.py")
        self.assertNotIn("EXCLUDED.phone", src)
        self.assertIn("sms_enabled = False", src)
        self.assertNotIn("EXCLUDED.sms_enabled", src)

    def test_markdown_message_blocks_protocol_relative_urls_2(self):
        """MarkdownMessage.jsx normalizeSafeHref must reject //, backslash, and %5c."""
        src = self._read("web/src/core/MarkdownMessage.jsx")
        self.assertIn("href.startsWith('//')", src)
        self.assertIn("/%5c/i.test(href)", src)

    def test_codification_and_blog_rate_limits_and_full_pdf_caps(self):
        """Section PDF and blog RSS must be rate-limited; full code PDF must cap merged bytes/pages."""
        nginx = self._read("web/nginx.conf")
        self.assertIn("codification/sections/[0-9]+/pdf", nginx)
        self.assertIn(r"blog/rss\.xml", nginx)

        codif = self._read("api/app/codification/routes.py")
        self.assertIn("_MAX_LINKED_PDF_BYTES = 100 * 1024 * 1024", codif)
        self.assertIn("raw = obj.read(remaining + 1)", codif)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_gallery_strips_exif_and_web_container_is_non_root(self):
        """gallery.py must strip EXIF metadata and web/Dockerfile must run non-root nginx on 8080."""
        gal_src = self._read("api/app/gallery.py")
        blog_utils_src = self._read("api/app/blog_utils.py")
        self.assertIn("def strip_image_metadata(", blog_utils_src)
        self.assertIn("strip_image_metadata", gal_src)
        self.assertIn("raw = _strip_image_metadata(raw, ext", gal_src)

        df_src = self._read("web/Dockerfile")
        self.assertIn("FROM nginxinc/nginx-unprivileged:", df_src)
        self.assertIn("USER 101", df_src)
        self.assertIn("EXPOSE 8080", df_src)

        nginx_src = self._read("web/nginx.conf")
        self.assertIn("listen 8080;", nginx_src)
        self.assertNotIn("listen 80;", nginx_src)

        demo_nginx_src = self._read("web/nginx.demo.conf")
        self.assertIn("listen 8080;", demo_nginx_src)
        self.assertNotIn("listen 80;", demo_nginx_src)

        stack_src = self._read("docker-stack.yml")
        self.assertIn("target: 8080", stack_src)
        self.assertNotIn("NET_BIND_SERVICE", stack_src)

    def test_public_search_and_list_endpoints_bound_query_length(self):
        """Public search/directory/pages/notices endpoints must bound q with Query(..., max_length=200)."""
        for rel in (
            "api/app/search.py",
            "api/app/pages.py",
            "api/app/directory.py",
            "api/app/notices.py",
        ):
            src = self._read(rel)
            self.assertIn('Query("", max_length=200)', src, f"Missing q max_length in {rel}")

    def test_relative_url_validators_block_backslashes_and_bulletin_is_bounded(self):
        """Notices, quick links, bulletins, and share-card must reject backslashes/%5c/control chars."""
        for rel in ("api/app/notices.py", "api/app/pages.py", "api/app/subscriptions.py"):
            src = self._read(rel)
            self.assertIn('"%5c"', src, f"Missing %5c check in {rel}")
        sub_src = self._read("api/app/subscriptions.py")
        self.assertIn("def _validate_bulletin_link(", sub_src)
        self.assertIn("subject: str = Field(..., max_length=200)", sub_src)
        self.assertIn("body: str = Field(..., max_length=10000)", sub_src)

        search_src = self._read("api/app/search.py")
        self.assertIn('.replace("\\\\", "/")', search_src)


class SourceChecks4Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def _func_src(self, rel_path: str, func_name: str) -> str:
        src = self._read(rel_path)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name
        )
        return ast.get_source_segment(src, fn) or ""

    def test_public_search_filters_embargoed_notices_and_unpublished_code_chapters(self):
        """search.py must filter city_notices by publish_at <= now() and join code_chapters.is_published."""
        src = self._read("api/app/search.py")
        self.assertEqual(src.count("publish_at <= now()"), 5)  # 2 blog + 3 city_notices
        self.assertIn("JOIN code_chapters c ON c.id = s.chapter_id", src)
        self.assertIn("WHERE s.is_published = TRUE AND c.is_published = TRUE", src)

    def test_url_scheme_validation_in_pages_and_directory_locations(self):
        """Quick links and directory locations must validate URL schemes server-side."""
        pages_src = self._read("api/app/pages.py")
        self.assertIn("def _validate_quick_link_url(", pages_src)
        self.assertIn("_validate_quick_link_url(body.url)", self._func_src("api/app/pages.py", "create_quick_link"))
        self.assertIn("_validate_quick_link_url(body.url)", self._func_src("api/app/pages.py", "update_quick_link"))

        self.assertIn("_clean_optional_url(body.website_url)", self._func_src("api/app/directory.py", "create_location"))
        self.assertIn("_clean_optional_url(body.website_url)", self._func_src("api/app/directory.py", "update_location"))

    def test_forms_poll_results_aggregate_in_sql(self):
        """_compute_poll_results must aggregate votes in SQL instead of loading all submission rows."""
        src = self._func_src("api/app/forms.py", "_compute_poll_results")
        self.assertIn("SELECT COUNT(*) FROM city_form_submissions", src)
        self.assertIn("jsonb_each_text(s.responses)", src)
        self.assertNotIn("SELECT responses FROM city_form_submissions", src)
