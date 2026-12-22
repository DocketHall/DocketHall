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

ASSETS_PATH = ROOT / "api" / "app" / "complaints" / "assets.py"

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

REPO_ROOT = REPO

ROOT_2 = REPO

SLA_PY = REPO_ROOT / "api" / "app" / "sla.py"

def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")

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

ENFORCEMENT_PY = REPO_ROOT / "api" / "app" / "complaints" / "enforcement.py"

ENFORCEMENT_PATH = ROOT / "api" / "app" / "complaints" / "enforcement.py"

def _func_block(src: str, def_prefix: str, length: int = 1800) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

REPO_ROOT_2 = REPO

APP_ROOT = REPO_ROOT_2 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

REPO_ROOT_3 = REPO

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
    def test_delete_asset_audits_inside_connection_context(self) -> None:
        src = ASSETS_PATH.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(ASSETS_PATH))
        fn = next(
            (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "delete_asset"),
            None,
        )
        self.assertIsNotNone(fn, "delete_asset not found in complaints/assets.py")
        with_blocks = [n for n in ast.walk(fn) if isinstance(n, ast.With)]
        self.assertTrue(
            any("record_audit" in (ast.get_source_segment(src, w) or "") for w in with_blocks),
            "record_audit(..., conn=conn) must be called inside the connection/transaction context",
        )

    def test_complaints_use_per_complaint_upload_token_hash(self):
        schema_src = (API_APP / "complaints" / "schema.py").read_text(encoding="utf-8")
        self.assertIn("upload_token_hash", schema_src)
        self.assertIn("ALTER TABLE complaints ADD COLUMN IF NOT EXISTS upload_token_hash", schema_src)

        helpers_src = (API_APP / "complaints" / "helpers.py").read_text(encoding="utf-8")
        self.assertNotIn("_platform_signing_key", helpers_src)
        self.assertNotIn("_complaint_upload_token", helpers_src)
        self.assertIn("secrets.token_urlsafe(32)", helpers_src)
        self.assertIn("_hash_upload_token", helpers_src)

        enf_src = (API_APP / "complaints" / "enforcement.py").read_text(encoding="utf-8")
        self.assertIn("upload_token_hash", enf_src)
        self.assertIn("_hash_upload_token", enf_src)
        self.assertNotIn("_complaint_upload_token", enf_src)

    def test_forms_and_sla_validate_forward_and_escalation_emails(self):
        forms_src = (API_APP / "forms.py").read_text(encoding="utf-8")
        self.assertIn("def parse_and_validate_forward_emails(", forms_src)
        self.assertIn("def normalize_forward_emails(", forms_src)
        self.assertIn("_MAX_FORWARD_EMAILS = 10", forms_src)
        self.assertNotIn('if "@" in e', forms_src)

        exec_admin_src = (API_APP / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        self.assertIn("normalize_forward_emails", exec_admin_src)

        sla_src = (API_APP / "sla.py").read_text(encoding="utf-8")
        self.assertIn("parse_and_validate_forward_emails", sla_src)
        self.assertIn("normalize_forward_emails", sla_src)
        self.assertNotIn('if "@" in e', sla_src)

    def test_sla_queries_are_bounded_and_digest_uses_sla_digest_key(self):
        sla_src = (ROOT_2 / "api" / "app" / "sla.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(sla_src.count("LIMIT 500"), 3)
        self.assertIn('"sla_digest"', sla_src)
        self.assertNotIn('"permits_updated"', sla_src)

    def test_trigger_sla_digest_rate_limits(self):
        fn = _func_source(SLA_PY, "trigger_sla_digest")
        self.assertIn("require_not_demo_mode", fn)
        self.assertIn('rate_limiter.check("sla_escalation_digest"', fn)
        self.assertIn("status_code=429", fn)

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

    def test_post_complaint_message_locks_row_rejects_terminal_and_caps_messages(self):
        src = ENFORCEMENT_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES = 50", src)
        self.assertIn('_TERMINAL_COMPLAINT_STATUSES = frozenset({"resolved", "dismissed"})', src)

        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("with pool.connection() as conn, conn.transaction():", fn)
        self.assertIn("SELECT {} FROM complaints WHERE id = %s FOR UPDATE", fn)
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", fn)
        self.assertIn("status_code=409", fn)
        self.assertIn("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s", fn)
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", fn)
        self.assertIn("status_code=429", fn)

        # Verify row lock and cap check happen before inserting the message
        lock_idx = fn.index("SELECT {} FROM complaints WHERE id = %s FOR UPDATE")
        cap_idx = fn.index("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s")
        ins_idx = fn.index("INSERT INTO complaint_messages")
        self.assertLess(lock_idx, cap_idx)
        self.assertLess(cap_idx, ins_idx)

        # Outbound emails must remain outside the DB transaction block
        email_idx = fn.index("send_direct_email(")
        self.assertLess(ins_idx, email_idx)

    def test_post_complaint_message_locks_row_inside_transaction(self):
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("conn.transaction():", fn)
        self.assertIn("FROM complaints WHERE id = %s FOR UPDATE", fn)
        self.assertLess(
            fn.index("conn.transaction():"),
            fn.index("FROM complaints WHERE id = %s FOR UPDATE"),
        )
        self.assertLess(
            fn.index("FROM complaints WHERE id = %s FOR UPDATE"),
            fn.index("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s"),
        )

    def test_post_complaint_message_blocks_non_manager_on_terminal_status(self):
        src = ENFORCEMENT_PY.read_text(encoding="utf-8")
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", src)
        self.assertIn('"resolved"', src)
        self.assertIn('"dismissed"', src)
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", fn)
        self.assertIn("status_code=409", fn)

    def test_post_complaint_message_enforces_public_message_cap(self):
        src = ENFORCEMENT_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES = 50", src)
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", fn)
        self.assertIn("status_code=429", fn)

    def test_post_complaint_message_sends_emails_outside_transaction(self):
        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        tx_pos = fn.index("conn.transaction():")
        email_pos = fn.index("send_direct_email(")
        notify_pos = fn.index("send_notification_email(")
        self.assertLess(tx_pos, email_pos)
        self.assertLess(tx_pos, notify_pos)
        # Ensure email calls are at function body indentation (outside transaction block)
        for line in fn.splitlines():
            if "send_direct_email(" in line or "send_notification_email(" in line:
                self.assertEqual(len(line) - len(line.lstrip()), 8)

    def test_complaint_codification_and_notice_uploads_strip_exif_and_validate_mime(self) -> None:
        complaints = (ROOT / "api" / "app" / "complaints" / "enforcement.py").read_text(encoding="utf-8")
        c_block = _func_block(complaints, "async def upload_complaint_document(", 2800)
        self.assertIn("validate_document_upload(safe_name, raw)", c_block)
        self.assertIn("strip_image_metadata(raw, ext", c_block)
        self.assertLess(c_block.index("strip_image_metadata(raw, ext"), c_block.index("hashlib.sha256(raw)"))

        codif = (ROOT / "api" / "app" / "codification" / "routes.py").read_text(encoding="utf-8")
        ci_block = _func_block(codif, "async def upload_section_image(", 1400)
        self.assertIn("strip_image_metadata(data, ext", ci_block)

        notices = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        n_block = _func_block(notices, "async def upload_notice_attachment(", 1800)
        self.assertIn("validate_document_upload(orig, raw, allowed_exts=_ALLOWED_NOTICE_EXTS)", n_block)
        self.assertIn("strip_image_metadata(raw, ext", n_block)
        self.assertNotIn("file.content_type", n_block)

    def test_sla_enforces_module_gates_rule_scoping_and_demo_guards(self):
        src, tree = _parse_file("sla.py")

        eval_src = ast.get_source_segment(src, _find_func(tree, "evaluate_sla_alerts")) or ""
        self.assertIn('is_module_enabled("records")', eval_src)
        self.assertIn('is_module_enabled("complaints")', eval_src)
        self.assertIn('is_module_enabled("permits")', eval_src)
        self.assertIn('if not is_module_enabled(rule["module_id"]):', eval_src)

        list_src = ast.get_source_segment(src, _find_func(tree, "list_sla_rules")) or ""
        self.assertIn("_permitted_sla_modules(user)", list_src)
        self.assertIn('is_module_enabled(r["module_id"])', list_src)

        upd_src = ast.get_source_segment(src, _find_func(tree, "update_sla_rule")) or ""
        self.assertIn('require_not_demo_mode("Updating SLA rules")', upd_src)

        dig_src = ast.get_source_segment(src, _find_func(tree, "run_sla_escalation_digest")) or ""
        self.assertIn('is_module_enabled(rule["module_id"])', dig_src)

        trig_src = ast.get_source_segment(src, _find_func(tree, "trigger_sla_digest")) or ""
        self.assertIn('require_not_demo_mode("Running SLA escalation digest")', trig_src)

    def test_generate_due_pm_work_orders_uses_for_update_skip_locked(self):
        pm_src = _func_source_2("api/app/complaints/assets.py", "generate_due_pm_work_orders")
        self.assertIn("FOR UPDATE OF a SKIP LOCKED", pm_src)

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


class SourceChecks2Tests(unittest.TestCase):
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

    def test_complaint_documents_have_rate_limits_cap_and_constant_time_compare(self):
        """Complaint document uploads/downloads must be rate-limited, capped for public uploads, and use compare_digest."""
        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn('"/api/complaints/documents"', rl_src)
        self.assertIn('"/api/complaints/documents/download"', rl_src)

        up_src = self._func_src("api/app/complaints/enforcement.py", "upload_complaint_document")
        self.assertIn("MAX_PUBLIC_COMPLAINT_DOCS", up_src)
        self.assertIn("status_code=429", up_src)

        dl_src = self._func_src("api/app/complaints/enforcement.py", "download_complaint_document")
        self.assertIn("hmac.compare_digest(", dl_src)

    def test_public_complaint_log_and_records_avoid_n_plus_one_and_unbounded_reads(self):
        """Public complaint log must batch-fetch docs/activity with limit/offset; public records must filter/paginate in SQL."""
        comp_src = self._func_src("api/app/complaints/public.py", "public_complaint_log")
        self.assertIn("WHERE complaint_id = ANY(%s) AND is_confidential = FALSE", comp_src)
        self.assertIn("WHERE complaint_id = ANY(%s) AND is_internal = FALSE", comp_src)
        self.assertIn("LIMIT %s OFFSET %s", comp_src)
        self.assertNotIn("_fetch_docs(", comp_src)
        self.assertNotIn("_fetch_activity(", comp_src)

        rec_src = self._func_src("api/app/records.py", "list_public_records")
        self.assertIn("LIMIT %s OFFSET %s", rec_src)
        self.assertIn("safe_limit = max(1, min(int(limit), 500))", rec_src)

        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn('"/api/complaints/public-log"', rl_src)
        self.assertIn('"/api/records/public"', rl_src)
        self.assertIn('"/api/payments/webhook"', rl_src)


class SourceChecks3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.src = ENFORCEMENT_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.src, filename=str(ENFORCEMENT_PATH))

    def _get_func(self, name: str) -> ast.FunctionDef:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        self.fail(f"Function {name!r} not found in {ENFORCEMENT_PATH}")

    def test_complaint_message_constants_defined(self) -> None:
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES = 50", self.src)
        self.assertIn('_TERMINAL_COMPLAINT_STATUSES = frozenset({"resolved", "dismissed"})', self.src)

    def test_post_complaint_message_locks_inside_transaction_and_guards_terminal_and_cap(self) -> None:
        fn = self._get_func("post_complaint_message")
        fn_src = ast.get_source_segment(self.src, fn) or ""

        self.assertIn("FROM complaints WHERE id = %s FOR UPDATE", fn_src)
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", fn_src)
        self.assertIn("status_code=409", fn_src)
        self.assertIn("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s", fn_src)
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", fn_src)
        self.assertIn("status_code=429", fn_src)

        # Verify FOR UPDATE query and guards occur inside `with conn.transaction():`
        tx_nodes: list[ast.With] = []
        for node in ast.walk(fn):
            if isinstance(node, ast.With):
                for item in node.items:
                    ctx = ast.get_source_segment(self.src, item.context_expr) or ""
                    if "conn.transaction()" in ctx:
                        tx_nodes.append(node)
        self.assertEqual(len(tx_nodes), 1, "Expected exactly one conn.transaction() block in post_complaint_message")
        tx_src = ast.get_source_segment(self.src, tx_nodes[0]) or ""
        self.assertIn("FROM complaints WHERE id = %s FOR UPDATE", tx_src)
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", tx_src)
        self.assertIn("status_code=409", tx_src)
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", tx_src)
        self.assertIn("status_code=429", tx_src)

        # Verify outbound emails are sent outside the DB transaction / connection block
        self.assertNotIn("send_direct_email", tx_src)
        self.assertNotIn("send_notification_email", tx_src)
