"""Regression tests for Round 98 blog security & hardening."""
from __future__ import annotations

import asyncio
import pathlib
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import blog_utils  # noqa: E402
from api.app.blog import helpers as blog_helpers, routes as blog_routes  # noqa: E402


class SecurityRound98Tests(unittest.TestCase):
    def test_row_to_post_public_omits_created_by_and_pending_comment_count(self):
        now = datetime.now(timezone.utc)
        row = (
            1, 2, "post-slug", "Title", "Lead", "Body", ["news"], "City Comms",
            False, "", False, True, now, None, True, "", "staff_user_1", now, now,
            "general", "General", "moderated", "always", True, True, 3, 7,
        )
        staff_post = blog_helpers._row_to_post(row)
        self.assertEqual(staff_post["created_by"], "staff_user_1")
        self.assertEqual(staff_post["pending_comment_count"], 7)

        pub_post = blog_helpers._row_to_post(row, public=True)
        self.assertNotIn("created_by", pub_post)
        self.assertNotIn("pending_comment_count", pub_post)
        self.assertEqual(pub_post["approved_comment_count"], 3)

    def test_strip_image_metadata_strict_rejects_corrupt_and_runs_in_threadpool(self):
        with self.assertRaises(ValueError):
            blog_utils.strip_image_metadata(b"\x89PNG\r\n\x1a\ncorrupt-payload", "png", strict=True)

        fake_file = MagicMock(filename="bad.png")
        fake_file.read = AsyncMock(return_value=b"\x89PNG\r\n\x1a\ncorrupt-payload")
        with (
            patch.object(blog_routes, "run_in_threadpool", side_effect=ValueError("Invalid or unsupported image file")) as tp_mock,
            self.assertRaises(HTTPException) as ctx,
        ):
            asyncio.run(blog_routes._upload_validated_image(fake_file, "blog/posts/1"))
        self.assertEqual(ctx.exception.status_code, 400)
        tp_mock.assert_called_once()

    def test_blog_write_endpoints_enforce_demo_mode(self):
        req = MagicMock()
        user = {"username": "demo"}
        with patch.object(blog_routes, "require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as c1:
                blog_routes.create_category(blog_routes.CategoryIn(name="News"), user)
            self.assertEqual(c1.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c2:
                blog_routes.update_category(1, blog_routes.CategoryPatch(name="News"), user)
            self.assertEqual(c2.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c3:
                blog_routes.create_post(blog_routes.PostIn(category_id=1, title="Hello"), req, user)
            self.assertEqual(c3.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c4:
                blog_routes.update_post(1, blog_routes.PostPatch(title="Hello"), req, user)
            self.assertEqual(c4.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c5:
                blog_routes.moderate_comment(1, blog_routes.CommentModerateIn(status="approved"), user)
            self.assertEqual(c5.exception.status_code, 403)

    def test_all_12_blog_routes_audit_calls_use_five_arg_signature(self):
        import ast

        src = (ROOT / "api" / "app" / "blog" / "routes.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        audit_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit"
        ]
        self.assertEqual(len(audit_calls), 12)
        for call in audit_calls:
            self.assertGreaterEqual(len(call.args), 5)


if __name__ == "__main__":
    unittest.main()
