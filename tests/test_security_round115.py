from __future__ import annotations

import ast
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


def _parse(rel_path: str) -> tuple[str, ast.Module]:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    return src, ast.parse(src, filename=rel_path)


def _get_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")


def _depends_targets(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    targets: set[str] = set()
    defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
    for default in defaults:
        if isinstance(default, ast.Call) and isinstance(default.func, ast.Name) and default.func.id == "Depends":
            if default.args and isinstance(default.args[0], ast.Name):
                targets.add(default.args[0].id)
    for dec in fn.decorator_list:
        if isinstance(dec, ast.Call):
            for kw in dec.keywords:
                if kw.arg == "dependencies" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    for elt in kw.value.elts:
                        if isinstance(elt, ast.Call) and isinstance(elt.func, ast.Name) and elt.func.id == "Depends":
                            if elt.args and isinstance(elt.args[0], ast.Name):
                                targets.add(elt.args[0].id)
    return targets


def _find_calls(node: ast.AST, func_name: str) -> list[ast.Call]:
    calls: list[ast.Call] = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            if isinstance(sub.func, ast.Name) and sub.func.id == func_name:
                calls.append(sub)
            elif isinstance(sub.func, ast.Attribute) and sub.func.attr == func_name:
                calls.append(sub)
    return calls


class TestSecurityRound115(unittest.TestCase):
    def test_integrations_mutating_routes_require_infra_admin_and_recent_reauth(self):
        _, tree = _parse("api/app/integrations.py")
        mutating_routes = [
            "update_google_cloud_config",
            "delete_google_cloud_config",
            "update_email_config",
            "delete_email_config",
            "update_print_mail_config",
            "delete_print_mail_config",
        ]
        for fn_name in mutating_routes:
            fn = _get_func(tree, fn_name)
            deps = _depends_targets(fn)
            self.assertIn("require_infra_admin", deps, f"{fn_name} missing require_infra_admin")
            self.assertIn("require_recent_reauth", deps, f"{fn_name} missing require_recent_reauth")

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

    def test_complaints_enforcement_strict_exif_strip(self):
        _, tree = _parse("api/app/complaints/enforcement.py")
        upload_fn = _get_func(tree, "upload_complaint_document")
        calls = _find_calls(upload_fn, "strip_image_metadata")
        self.assertTrue(calls, "upload_complaint_document must call strip_image_metadata")
        for call in calls:
            strict_kw = [kw for kw in call.keywords if kw.arg == "strict"]
            self.assertTrue(
                strict_kw and isinstance(strict_kw[0].value, ast.Constant) and strict_kw[0].value.value is True,
                "upload_complaint_document must pass strict=True to strip_image_metadata",
            )

    def test_calendar_ics_download_sets_nosniff(self):
        src, tree = _parse("api/app/calendar_mod.py")
        fn = _get_func(tree, "download_event_ics")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("X-Content-Type-Options", fn_src)
        self.assertIn("nosniff", fn_src)


if __name__ == "__main__":
    unittest.main()
