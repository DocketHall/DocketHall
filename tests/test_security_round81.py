"""Regression tests for Round 81 security hardening fixes."""
import ast
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound81Tests(unittest.TestCase):
    def test_enforcement_passes_include_complainant_private_and_audits_uploads(self):
        enf_src = (ROOT / "api" / "app" / "complaints" / "enforcement.py").read_text(encoding="utf-8")
        # Staff responses go through _load_staff_case, which always applies the private-data gate.
        gated = enf_src.count("include_complainant_private=") + enf_src.count("_load_staff_case(conn, complaint_id, ")
        self.assertGreaterEqual(gated, 4)
        helpers = (ROOT / "api" / "app" / "complaints" / "helpers.py").read_text(encoding="utf-8")
        case_src = helpers.split("def _load_staff_case(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("include_complainant_private=can_view_private", case_src)
        self.assertIn("include_confidential=can_view_private", case_src)
        self.assertIn('"complaint.document_uploaded"', enf_src)
        self.assertIn("'document_uploaded'", enf_src)
        self.assertIn("with conn.transaction():", enf_src.split("def post_complaint_message", 1)[1])

    def test_assets_unique_violation_and_structured_record_audit(self):
        assets_src = (ROOT / "api" / "app" / "complaints" / "assets.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(assets_src.count("except UniqueViolation as exc:"), 2)

        tree = ast.parse(assets_src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit":
                self.assertGreaterEqual(len(node.args), 5, f"Legacy 3-arg record_audit in assets.py:{node.lineno}")

    def test_work_order_foreign_key_violation_handled(self):
        from fastapi import HTTPException
        from app.complaints.public import WorkOrderIn, _create_work_order_row

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        with self.assertRaises(HTTPException) as ctx:
            _create_work_order_row(
                mock_conn,
                WorkOrderIn(description="Fix sign", asset_record_id=999999),
            )
        self.assertEqual(ctx.exception.status_code, 400)

        pub_src = (ROOT / "api" / "app" / "complaints" / "public.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(pub_src.count("except ForeignKeyViolation as exc:"), 2)
