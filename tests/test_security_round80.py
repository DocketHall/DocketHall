"""Regression tests for Round 80 security hardening fixes."""
import ast
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound80Tests(unittest.TestCase):
    def test_activity_and_messages_mask_complainant_identity_when_not_view_private(self):
        from app.complaints.helpers import _fetch_activity, _fetch_messages

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchall.return_value = [
            (1, 10, "submitted", "resident_alice", False, "Filed", None),
            (2, 10, "updated", "clerk_bob", False, "Assigned", None),
        ]
        act = _fetch_activity(
            mock_conn,
            10,
            include_internal=True,
            include_complainant_private=False,
            complainant_username="resident_alice",
        )
        self.assertEqual(act[0]["actor_username"], "Resident")
        self.assertEqual(act[1]["actor_username"], "clerk_bob")

        mock_conn.execute.return_value.fetchall.return_value = [
            (1, 10, "resident_alice", "applicant", False, "Hello", None),
            (2, 10, "clerk_bob", "admin_staff", False, "Hi", None),
        ]
        msgs = _fetch_messages(
            mock_conn,
            10,
            include_internal=True,
            include_sender=True,
            include_complainant_private=False,
            complainant_username="resident_alice",
        )
        self.assertEqual(msgs[0]["sender_username"], "Resident")
        self.assertEqual(msgs[1]["sender_username"], "clerk_bob")

    def test_complaints_batch_loading_and_mine_limit(self):
        pub_src = (ROOT / "api" / "app" / "complaints" / "public.py").read_text(encoding="utf-8")
        self.assertIn("ORDER BY id DESC LIMIT 200", pub_src)
        self.assertIn("_batch_fetch_docs", pub_src)
        self.assertIn("_batch_fetch_activity", pub_src)
        self.assertIn("_batch_fetch_messages", pub_src)
        self.assertIn("_batch_fetch_reinspections", pub_src)
        self.assertIn("_batch_fetch_linked_code_sections", pub_src)

    def test_work_order_status_normalized_and_audit_structured(self):
        pub_src = (ROOT / "api" / "app" / "complaints" / "public.py").read_text(encoding="utf-8")
        self.assertIn("next_status = body.status.strip().lower() if body.status is not None else None", pub_src)
        self.assertNotIn("body.status ==", pub_src)
        self.assertNotIn("body.status in", pub_src)

        tree = ast.parse(pub_src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit":
                self.assertGreaterEqual(len(node.args), 5, f"Legacy 3-arg record_audit in public.py:{node.lineno}")
