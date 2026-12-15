# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 32 security hardening regression tests."""

import ast
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))


def _func_block(src: str, def_prefix: str, length: int = 1800) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]


class TestRound32SecurityStaticTests(unittest.TestCase):
    """Static and AST guards verifying Round 32 fixes remain in place."""

    def test_complaint_codification_and_notice_uploads_strip_exif_and_validate_mime(self) -> None:
        complaints = (ROOT / "api" / "app" / "complaints" / "enforcement.py").read_text(encoding="utf-8")
        c_block = _func_block(complaints, "async def upload_complaint_document(", 2800)
        self.assertIn("validate_document_upload(safe_name, raw)", c_block)
        self.assertIn("strip_image_metadata(raw, ext)", c_block)
        self.assertLess(c_block.index("strip_image_metadata(raw, ext)"), c_block.index("hashlib.sha256(raw)"))

        codif = (ROOT / "api" / "app" / "codification" / "routes.py").read_text(encoding="utf-8")
        ci_block = _func_block(codif, "async def upload_section_image(", 1400)
        self.assertIn("strip_image_metadata(data, ext)", ci_block)

        notices = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        n_block = _func_block(notices, "async def upload_notice_attachment(", 1800)
        self.assertIn("validate_document_upload(orig, raw, allowed_exts=_ALLOWED_NOTICE_EXTS)", n_block)
        self.assertIn("strip_image_metadata(raw, ext)", n_block)
        self.assertNotIn("file.content_type", n_block)

    def test_all_router_delete_endpoints_enforce_demo_mode_guard(self) -> None:
        """Every @router.delete handler in api/app must enforce require_not_demo_mode or is_demo_mode."""
        missing: list[str] = []
        for p in sorted((ROOT / "api" / "app").rglob("*.py")):
            src = p.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(p))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in node.decorator_list:
                        if (
                            isinstance(dec, ast.Call)
                            and isinstance(dec.func, ast.Attribute)
                            and dec.func.attr == "delete"
                        ):
                            body_src = ast.get_source_segment(src, node) or ""
                            if "require_not_demo_mode" not in body_src and "is_demo_mode" not in body_src:
                                missing.append(f"{p.relative_to(ROOT)}:{node.lineno} {node.name}")
        self.assertEqual(missing, [], f"DELETE endpoints missing demo mode guard: {missing}")

    def test_extract_section_pdf_and_ai_delete_calendar_enforce_demo_mode(self) -> None:
        bulk = (ROOT / "api" / "app" / "codification" / "bulk_import.py").read_text(encoding="utf-8")
        ex_block = _func_block(bulk, "async def extract_section_pdf_text(", 600)
        self.assertIn("require_not_demo_mode(", ex_block)

        ai_admin = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        cal_block = _func_block(ai_admin, 'if name == "delete_calendar_event":', 500)
        self.assertIn("is_demo_mode()", cal_block)

    def test_bulk_import_validates_source_pdf_url(self) -> None:
        bulk = (ROOT / "api" / "app" / "codification" / "bulk_import.py").read_text(encoding="utf-8")
        self.assertIn("_validate_optional_source_pdf_url", bulk)
        upsert_block = _func_block(bulk, "def _upsert_section_tree(", 2000)
        self.assertIn('_validate_optional_source_pdf_url(str(sec.get("source_pdf_url") or ""))', upsert_block)

    def test_ai_billing_tools_use_shared_payment_ledger_and_sync_utility_balance(self) -> None:
        bills = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        helper_block = _func_block(bills, "def apply_bill_payment(", 2600)
        self.assertIn("INSERT INTO bill_transactions", helper_block)
        self.assertIn('next_status = "paid" if (due_cents > 0 and new_paid >= due_cents) else "partial"', helper_block)
        self.assertIn("sync_utility_account_balance(conn, row[3])", helper_block)
        self.assertIn('record_audit(actor_username, "bill.payment_recorded"', helper_block)

        ai_admin = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        pay_block = _func_block(ai_admin, 'if name == "record_bill_payment":', 2600)
        self.assertIn("from ..payments.bills import apply_bill_payment", pay_block)
        self.assertIn("apply_bill_payment(conn, existing[0], pay_cents, method, pref, username, notes=notes)", pay_block)

        upd_block = _func_block(ai_admin, 'if name == "update_bill":', 4000)
        self.assertIn("sync_utility_account_balance(conn, row[3])", upd_block)
        self.assertIn('record_audit(username, "bill.updated"', upd_block)

    def test_docker_stack_encrypts_swarm_overlay_network(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        for net_name in ("frontend", "backend"):
            net_idx = stack.index(f"  {net_name}:\n")
            net_block = stack[net_idx : net_idx + 180]
            self.assertIn("driver: overlay", net_block)
            self.assertIn("driver_opts:", net_block)
            self.assertIn('encrypted: "true"', net_block)


if __name__ == "__main__":
    unittest.main()
