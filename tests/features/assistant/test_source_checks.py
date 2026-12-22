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

from tests.support.paths import REPO

ROOT = REPO

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

REPO_ROOT = REPO

ROOT_2 = REPO

def _parse(rel_path: str) -> ast.Module:
    return ast.parse((ROOT_2 / rel_path).read_text(encoding="utf-8"), filename=rel_path)

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _depends_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
    for default in defaults:
        if isinstance(default, ast.Call):
            callee = default.func
            if isinstance(callee, ast.Name) and callee.id == "Depends" and default.args:
                arg0 = default.args[0]
                if isinstance(arg0, ast.Name):
                    names.add(arg0.id)
                elif isinstance(arg0, ast.Attribute):
                    names.add(arg0.attr)
    return names

REPO = REPO

def _func_block(src: str, def_prefix: str, length: int = 350) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

def _func_block_2(src: str, def_prefix: str, length: int = 1800) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

REPO_ROOT_2 = REPO

APP_ROOT = REPO_ROOT_2 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

REPO_ROOT_3 = REPO

def _func_node(rel_path: str, func_name: str) -> ast.AST:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    node = _func_node(rel_path, func_name)
    return ast.get_source_segment(src, node) or ""


class SourceChecksTests(unittest.TestCase):
    def test_ai_exec_ops_permits_validates_status_and_module_id(self):
        src = (API_APP / "ai_assistant" / "exec_ops_permits.py").read_text(encoding="utf-8")
        rest_src = (API_APP / "ai_assistant" / "rest_actions.py").read_text(encoding="utf-8")
        self.assertIn("apply_permit_status_change(", rest_src)
        helpers_src = (API_APP / "permits" / "helpers.py").read_text(encoding="utf-8")
        self.assertIn("new_status not in PERMIT_STATUSES", helpers_src)
        self.assertIn("get_all_registered_modules", src)

    def test_sse_providers_and_routes_hardening(self):
        providers_src = (ROOT / "api" / "app" / "ai_assistant" / "providers.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_SSE_LINE_BYTES", providers_src)
        self.assertIn("_MAX_SSE_TOTAL_BYTES", providers_src)
        self.assertIn("readline_fn(_MAX_SSE_LINE_BYTES + 1)", providers_src)
        self.assertNotIn("for raw_line in resp:", providers_src)

        routes_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("_PUBLIC_AI_STREAM_SEM = threading.Semaphore(", routes_src)
        self.assertIn("_STAFF_AI_STREAM_SEM = threading.Semaphore(", routes_src)
        self.assertIn("queue.Queue(maxsize=_MAX_SSE_QUEUE_ITEMS)", routes_src)
        self.assertIn("cancel_ev = threading.Event()", routes_src)
        self.assertIn("cancel_ev.set()", routes_src)

    def test_ai_config_external_search_urls_elements_bounded(self):
        ai_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("list[Annotated[str, Field(max_length=500)]]", ai_src)

    def test_ai_config_mutations_require_infra_admin_and_recent_reauth(self):
        tree = _parse("api/app/ai_assistant/routes.py")
        for fn_name in ("save_ai_config", "delete_ai_config"):
            deps = _depends_names(_find_func(tree, fn_name))
            self.assertIn("require_infra_admin", deps, f"{fn_name} must retain require_infra_admin")
            self.assertIn("require_recent_reauth", deps, f"{fn_name} must enforce require_recent_reauth")

    def test_ai_city_code_tools_filter_unpublished_ancestors(self):
        src = (ROOT_2 / "api/app/ai_assistant/exec_search_records.py").read_text(encoding="utf-8")
        self.assertIn("WITH RECURSIVE anc", src)
        self.assertIn("WHERE anc.is_published = FALSE", src)
        self.assertGreaterEqual(src.count("_PUBLISHED_ANCESTORS_SQL"), 3)

    def test_demo_mode_middleware_blocks_ai_and_payment_admin(self) -> None:
        src = (REPO / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"/api/ai/config"', src)
        self.assertIn('"/api/payments/admin"', src)

    def test_ai_confirm_tokens_have_15m_ttl_and_single_use_jti(self) -> None:
        src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("_AI_CONFIRM_TTL_SEC = 900", src)
        self.assertIn("ai_consumed_confirm_tokens", src)
        self.assertIn("ON CONFLICT (jti) DO NOTHING RETURNING jti", src)
        self.assertIn("Duplicate confirmation token in request.", src)

    def test_public_ai_enforces_notice_schedule_and_portal_cards(self) -> None:
        agendas = (ROOT / "api" / "app" / "ai_assistant" / "exec_agendas_cms.py").read_text(
            encoding="utf-8"
        )
        list_notices_block = _func_block(agendas, 'if name == "list_notices":', 700)
        self.assertIn("is_published = TRUE AND publish_at <= now()", list_notices_block)
        self.assertIn("AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})", list_notices_block)

        search_rec = (ROOT / "api" / "app" / "ai_assistant" / "exec_search_records.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("is_published = TRUE AND publish_at <= now()", search_rec)
        self.assertIn("AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})", search_rec)
        self.assertIn("is_public_card_enabled", search_rec)

        helpers = (ROOT / "api" / "app" / "ai_assistant" / "tool_helpers.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("_PUBLIC_TOOL_CARDS", helpers)
        self.assertIn("is_public_card_enabled(card_id)", helpers)

    def test_extract_section_pdf_and_ai_delete_calendar_enforce_demo_mode(self) -> None:
        bulk = (ROOT / "api" / "app" / "codification" / "bulk_import.py").read_text(encoding="utf-8")
        ex_block = _func_block_2(bulk, "async def extract_section_pdf_text(", 600)
        self.assertIn("require_not_demo_mode(", ex_block)

        ai_admin = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        cal_block = _func_block_2(ai_admin, 'if name == "delete_calendar_event":', 500)
        self.assertIn("is_demo_mode()", cal_block)

    def test_bill_and_citation_ai_tools_validate_amount_static(self):
        src, tree = _parse_file("ai_assistant/exec_ops_permits.py")
        fn = _find_func(tree, "execute_ops_permits_tool")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertEqual(
            fn_src.count("not math.isfinite(amt_val) or amt_val <= 0.0 or amt_val > 1_000_000.0"),
            2,
            "Both create_utility_bill and create_citation must enforce finite positive bounded amount_due",
        )
        self.assertEqual(fn_src.count('amt = f"{amt_val:.2f}"'), 2)

    def test_ai_billing_tools_block_terminal_mutations(self):
        src, tree = _parse_file("ai_tools_ext/exec_admin.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "execute_admin_ext_tool")) or ""
        self.assertIn("except HTTPException as exc:", fn_src)
        rest_src, rest_tree = _parse_file("ai_assistant/rest_actions.py")
        upd_src = ast.get_source_segment(rest_src, _find_func(rest_tree, "_update_bill")) or ""
        self.assertIn("update_bill(found[0], BillPatchIn(**fields), user)", upd_src)

    def test_ai_tools_use_random_tokens_and_no_literal_temp(self):
        sr_src, sr_tree = _parse_file("ai_assistant/exec_search_records.py")
        sr_fn = ast.get_source_segment(sr_tree and sr_src, _find_func(sr_tree, "execute_search_records_tool")) or ""
        self.assertIn("secrets.token_hex(4).upper()", sr_fn)
        self.assertIn("_find_reservation_conflict(", sr_fn)
        self.assertNotIn("VALUES ('TEMP'", sr_fn)

        op_src, op_tree = _parse_file("ai_assistant/exec_ops_permits.py")
        op_fn = ast.get_source_segment(op_src, _find_func(op_tree, "execute_ops_permits_tool")) or ""
        for prefix in ("UTL", "CIT"):
            self.assertIn(
                f'f"{prefix}-{{year}}-{{',
                op_fn,
                f"Expected {prefix} reference format in exec_ops_permits.py",
            )
        self.assertGreaterEqual(op_fn.count("secrets.token_hex(4).upper()"), 2)
        self.assertGreaterEqual(op_fn.count("secrets.token_hex(6).upper()"), 2)

    def test_admin_routes_and_ai_tools_enforce_demo_mode(self):
        reg_src, reg_tree = _parse_file("registry.py")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(reg_src, _find_func(reg_tree, "apply_module_preset")) or "")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(reg_src, _find_func(reg_tree, "toggle_module_admin")) or "")

        b_src, b_tree = _parse_file("payments/bills.py")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(b_src, _find_func(b_tree, "update_billing_automation_settings")) or "")

        r_src, r_tree = _parse_file("permits/fees_and_renewals.py")
        self.assertIn("require_not_demo_mode(", ast.get_source_segment(r_src, _find_func(r_tree, "generate_recurring_renewals")) or "")

    def test_ai_toggle_module_and_update_code_section_source(self):
        op_src, op_tree = _parse_file("ai_assistant/exec_ops_permits.py")
        op_fn = ast.get_source_segment(op_src, _find_func(op_tree, "execute_ops_permits_tool")) or ""
        self.assertIn("record_audit(", op_fn)

        cv_src, cv_tree = _parse_file("ai_assistant/rest_actions.py")
        cv_fn = ast.get_source_segment(cv_src, _find_func(cv_tree, "_update_code_section")) or ""
        self.assertIn("update_section(", cv_fn)  # the REST route, which records the revision
        self.assertIn("Multiple code sections match", cv_fn)

    def test_ai_branding_alert_and_attachment_tools_check_is_demo_mode(self):
        cms_src = (APP_ROOT / "ai_assistant" / "exec_agendas_cms.py").read_text(encoding="utf-8")
        ops_src = (APP_ROOT / "ai_assistant" / "exec_ops_permits.py").read_text(encoding="utf-8")

        for tool_name, marker, src in (
            ("add_agenda_item_attachment", "def add_agenda_item_attachment_tool(", cms_src),
            ("update_urgent_alert", 'if name == "update_urgent_alert":', cms_src),
            ("update_branding", 'if name == "update_branding":', ops_src),
        ):
            idx = src.find(marker)
            self.assertNotEqual(idx, -1, f"Missing AI handler {tool_name}")
            block = src[idx : idx + 350]
            self.assertIn("is_demo_mode()", block, f"AI handler {tool_name} missing is_demo_mode() guard")

    def test_no_constant_temp_placeholders_in_programs_and_ai_permits(self):
        prog_src, prog_tree = _parse_file("calendar_programs.py")
        reg_src = ast.get_source_segment(prog_src, _find_func(prog_tree, "register_for_program")) or ""
        self.assertNotIn("VALUES ('',", reg_src)
        self.assertIn("secrets.token_hex(6)", reg_src)

        ai_src, _ = _parse_file("ai_assistant/exec_ops_permits.py")
        self.assertNotIn("VALUES ('TEMP'", ai_src)
        rest_src, _ = _parse_file("ai_assistant/rest_actions.py")
        self.assertIn("from ..permits.routes import create_permit", rest_src)

    def test_exec_search_records_static(self):
        src, _ = _parse_file("ai_assistant/exec_search_records.py")
        self.assertIn("from ..blog_utils import validate_optional_email", src)
        self.assertIn("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE", src)
        # Ensure lock happens before conflict check in create_facility_reservation
        idx_res = src.index('if name == "create_facility_reservation":')
        res_block = src[idx_res:]
        self.assertLess(
            res_block.index("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE"),
            res_block.index("_find_reservation_conflict("),
        )
        self.assertIn("validate_optional_email", res_block)
        idx_dir = src.index('if name == "create_directory_entry":')
        dir_block = src[idx_dir:src.index('if name == "create_faq":')]
        self.assertIn("validate_optional_email", dir_block)

    def test_exec_civic_and_exec_admin_static(self):
        civic_src = (REPO_ROOT_3 / "api/app/ai_tools_ext/exec_civic.py").read_text(encoding="utf-8")
        self.assertIn("FROM council_submissions WHERE id = %s FOR UPDATE", civic_src)
        self.assertNotIn("VALUES ('TEMP'", civic_src)
        self.assertIn("REC-{year}-TMP-", civic_src)
        rest_src = (REPO_ROOT_3 / "api/app/ai_assistant/rest_actions.py").read_text(encoding="utf-8")
        self.assertIn("add_fee_entry(", rest_src)  # the REST route, which refuses closed permits

        admin_src = (REPO_ROOT_3 / "api/app/ai_tools_ext/exec_admin.py").read_text(encoding="utf-8")
        self.assertIn("validate_optional_email", admin_src)
        self.assertIn("update_bill(found[0]", rest_src)  # the REST route, which locks the bill
        self.assertIn("FROM users WHERE username = %s FOR UPDATE", admin_src)
        self.assertIn(
            "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE",
            admin_src,
        )

    def test_decide_facility_reservation_locks_parent_facility_before_child_reservation(self):
        rest_src = _func_source("api/app/ai_assistant/rest_actions.py", "_decide_facility_reservation")
        self.assertIn("update_reservation(", rest_src)
        block = _func_source("api/app/calendar_mod.py", "update_reservation")
        fac_lock = block.index("FROM reservable_facilities WHERE id = %s FOR UPDATE")
        res_lock = block.index("FROM facility_reservations WHERE id = %s FOR UPDATE")
        self.assertLess(
            fac_lock,
            res_lock,
            "decide_facility_reservation must lock reservable_facilities before facility_reservations",
        )

    def test_exec_admin_mutating_tools_record_audit(self):
        src = _func_source("api/app/ai_tools_ext/exec_admin.py", "execute_admin_ext_tool")
        tools = (
            "delete_calendar_event",
            "update_directory_entry",
            "update_faq",
            "update_form",
        )
        for t in tools:
            idx = src.index(f'if name == "{t}":')
            next_idx = src.find('\n    if name == "', idx + 1)
            block = src[idx:] if next_idx == -1 else src[idx:next_idx]
            self.assertIn("record_audit(", block, f"AI tool {t} missing record_audit")

    def test_static_guards_for_round66_fixes(self):
        helpers_src = (ROOT / "api" / "app" / "ai_assistant" / "tool_helpers.py").read_text(encoding="utf-8")
        search_src = (ROOT / "api" / "app" / "ai_assistant" / "exec_search_records.py").read_text(encoding="utf-8")
        ops_src = (ROOT / "api" / "app" / "ai_assistant" / "exec_ops_permits.py").read_text(encoding="utf-8")
        agendas_src = (ROOT / "api" / "app" / "ai_assistant" / "exec_agendas_cms.py").read_text(encoding="utf-8")
        admin_src = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        routes_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")

        self.assertIn("SELECT id, name, daily_fee, hourly_fee, deposit_amount FROM reservable_facilities", helpers_src)
        self.assertIn("_compute_reservation_fee(rental_mode, st_min, en_min, fac[2] or \"\", fac[3] or \"\", deposit)", search_src)
        self.assertIn("Reservation date cannot be in the past.", search_src)
        self.assertIn("_wrap_untrusted(r[2])", search_src)
        self.assertEqual(ops_src.count("date.fromisoformat(due)"), 2)
        self.assertIn("_wrap_untrusted(row[10])", ops_src)
        self.assertIn("_wrap_untrusted(row[8])", ops_src)
        self.assertIn("_wrap_untrusted(p_snip[:600])", agendas_src)
        self.assertIn("_wrap_untrusted(json.dumps(r[3]))", admin_src)
        self.assertIn("require_recent_reauth(request)", routes_src)
        self.assertIn("citizen-submitted records", routes_src)

    def test_external_search_static_guards(self):
        src = (ROOT / "api" / "app" / "external_search.py").read_text(encoding="utf-8")
        self.assertIn("urllib.request.ProxyHandler({})", src)
        self.assertIn("_SEARCH_DEADLINE_SEC", src)
        self.assertIn("_MAX_SITE_FETCH_ATTEMPTS", src)
        self.assertIn("_is_skippable_asset_url", src)

    def test_save_ai_config_does_not_persist_env_keys_and_status_aligns_can_configure(self):
        routes_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn('store_g_key = encrypt_secret(new_g_key or (g_key if g_src == "integrations" else ""))', routes_src)
        self.assertIn('store_m_key = encrypt_secret(new_m_key or (m_key if m_src == "integrations" else ""))', routes_src)
        self.assertIn('is_infra = user.get("role") == "admin" and (not is_managed_hosting() or bool(user.get("is_platform_support")))', routes_src)
        self.assertIn("_PUBLIC_AI_STREAM_SEM.acquire(blocking=False)", routes_src)
        self.assertGreaterEqual(routes_src.count("_STAFF_AI_STREAM_SEM.acquire(blocking=False)"), 2)
        self.assertIn("sem = _PUBLIC_AI_STREAM_SEM if public_mode else _STAFF_AI_STREAM_SEM", routes_src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_docx_extractor_does_not_call_unbounded_zf_read(self):
        """AI DOCX text extractor must stream bounded chunks instead of zf.read()."""
        src = self._read("api/app/ai_assistant/tool_helpers.py")
        self.assertNotIn("zf.read(", src)
        self.assertIn("zf.open(info", src)
        self.assertIn("max_xml_bytes", src)

    def test_ai_tools_enforce_cross_module_rbac_and_finalized_agenda_immutability(self):
        """Cross-module AI tools must check secondary permissions and finalized agendas."""
        helpers_src = self._read("api/app/ai_assistant/tool_helpers.py")
        self.assertIn("_SECONDARY_TOOL_ACCESS", helpers_src)
        self.assertIn('"push_permit_to_agenda"', helpers_src)
        self.assertIn('"archive_item_to_records"', helpers_src)

        exec_src = self._read("api/app/ai_tools_ext/exec_civic.py")
        self.assertIn("def _check_agenda_mutable(", exec_src)
        self.assertGreaterEqual(
            exec_src.count("_check_agenda_mutable("),
            4,  # 1 definition + delete, merge and push handlers
            "All agenda-mutating AI tool handlers must call _check_agenda_mutable()",
        )
        # Assigning a todo and accepting a submission run the shared agenda code instead.
        rest_src = self._read("api/app/ai_assistant/rest_actions.py")
        self.assertIn("assign_backlog_item_to_agenda(", rest_src)
        self.assertIn("accept_council_submission(", rest_src)
        self.assertIn('has_permission(user, "records.manage")', exec_src)
        self.assertIn('has_permission(user, "agendas.manage")', exec_src)

    def test_ai_search_records_excludes_expired_auto_unpublished_docs(self):
        """AI public record search and file reader must exclude expired auto-unpublished documents."""
        src = self._read("api/app/ai_assistant/exec_search_records.py")
        self.assertGreaterEqual(
            src.count("auto_unpublish_on_expire = TRUE"),
            2,
            "Both search_records and read_record_file must exclude expired auto-unpublished documents",
        )

    def test_ai_add_permit_fee_validates_entry_type_and_finite_amount(self):
        """AI add_permit_fee tool must enforce finite bounded amounts and allowlisted entry_type."""
        src = self._read("api/app/ai_assistant/rest_actions.py")
        self.assertIn("math.isfinite(amount)", src)
        self.assertIn('{"fee", "payment", "refund", "waiver", "adjustment"}', src)

    def test_ai_document_readers_use_bounded_storage_reads_and_sanitize_errors(self):
        """AI read_permit_document and read_record_file must use _read_storage_object_limited."""
        permits_src = self._read("api/app/ai_assistant/exec_ops_permits.py")
        self.assertIn("_read_storage_object_limited(obj)", permits_src)
        self.assertNotIn("data = obj.read()", permits_src)
        self.assertIn('f"[Unable to read {fname_doc}]"', permits_src)

        records_src = self._read("api/app/ai_assistant/exec_search_records.py")
        self.assertIn("_read_storage_object_limited(obj)", records_src)
        self.assertNotIn("data = obj.read()", records_src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_ai_assistant_bounds_history_and_isolates_page_context(self):
        """AI assistant must cap history text/total chars and never append page_context to sys_instruction."""
        src = self._read("api/app/ai_assistant/routes.py")
        self.assertIn('role: Literal["user", "model"]', src)
        self.assertIn("text: str = Field(..., max_length=2000)", src)
        self.assertIn("_SAFE_PAGE_ROUTE_RE", src)
        self.assertIn("_MAX_AI_HISTORY_TOTAL_CHARS", src)
        self.assertNotIn("CURRENTLY OPEN PAGE IN UI", src)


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

    def test_ai_tools_validate_amounts_and_enums_and_fix_foia_fee_column(self):
        """AI admin/civic tool executors must validate numeric amounts and enums, and update fee_estimate."""
        admin_src = self._func_src("api/app/ai_tools_ext/exec_admin.py", "execute_admin_ext_tool")
        self.assertIn("math.isfinite(amt_val)", admin_src)
        self.assertIn("valid_methods", admin_src)

        civic_src = self._func_src("api/app/ai_tools_ext/exec_civic.py", "execute_civic_ext_tool")
        self.assertIn("valid_todo_statuses", civic_src)
        # The REST functions check these values.
        rest_src = self._read("api/app/ai_assistant/rest_actions.py")
        for call in ("update_bill(found[0]", "update_contractor(int(", "update_work_order(wo_id"):
            self.assertIn(call, rest_src)
        foia_src = self._func_src("api/app/ai_assistant/rest_actions.py", "_update_foia_request")
        self.assertIn("FOIA_STATUSES", foia_src)
        self.assertIn('fields["fee_estimate"]', foia_src)
