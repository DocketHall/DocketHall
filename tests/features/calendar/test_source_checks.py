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

REPO_ROOT = REPO

def _parse(rel_path: str) -> tuple[str, ast.Module]:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    return src, ast.parse(src, filename=rel_path)

def _get_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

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

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")

ROOT = REPO


class SourceChecksTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_public_tracking_numbers_have_entropy_and_redact_staff_notes(self):
        """Reservations, program registrations, and work orders must add random entropy and redact staff_notes."""
        cal_src = self._read("api/app/calendar_mod.py")
        self.assertIn("RES-{year}-{res_id:04d}-{secrets.token_hex(4).upper()}", cal_src)
        self.assertIn("check_public_confirm_email_rate_limit(", cal_src)
        tree = ast.parse(cal_src)
        lookup_fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "lookup_public_reservation"
        )
        lookup_src = ast.get_source_segment(cal_src, lookup_fn) or ""
        self.assertNotIn("staff_notes", lookup_src)

        prog_src = self._read("api/app/calendar_programs.py")
        self.assertIn("REG-{yr}-{reg_id:04d}-{secrets.token_hex(4).upper()}", prog_src)
        self.assertIn("check_public_confirm_email_rate_limit(", prog_src)
        self.assertNotIn("Hello {participant_name}", prog_src)

        comp_src = self._read("api/app/complaints/public.py")
        self.assertIn("WO-{yr}-{row[0]:04d}-{secrets.token_hex(4).upper()}", comp_src)

    def test_rate_limit_covers_reservation_lookup_and_pdf_endpoints(self):
        """App-level rate_limit.py must cover reservation public lookup and heavy PDF/OCR endpoints."""
        src = self._read("api/app/rate_limit.py")
        self.assertIn('("GET", "/api/calendar/reservations/public-lookup"', src)
        self.assertIn('("POST", "/api/pdf/check"', src)
        self.assertIn('("POST", "/api/pdf/remediate"', src)
        self.assertIn('("POST", "/api/pdf/accessible-html"', src)

    def test_public_query_params_bounded_on_share_card_and_calendar(self):
        """Share-card path and public calendar month/reservation_number must enforce max_length."""
        search_src = self._read("api/app/search.py")
        self.assertIn('path: str = Query("/", max_length=512)', search_src)

        cal_src = self._read("api/app/calendar_mod.py")
        self.assertIn('month: str = Query("", max_length=16)', cal_src)
        self.assertIn('reservation_number: str = Query("", max_length=64)', cal_src)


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

    def test_calendar_locks_facility_row_in_transaction_and_escapes_ics_cr(self):
        """create_public_reservation must lock the facility row with FOR UPDATE and _ics_esc must normalize CR."""
        res_src = self._func_src("api/app/calendar_mod.py", "create_public_reservation")
        self.assertIn("with pool.connection() as conn, conn.transaction():", res_src)
        self.assertIn("FROM reservable_facilities WHERE id = %s FOR UPDATE", res_src)

        ics_src = self._func_src("api/app/calendar_mod.py", "download_event_ics")
        self.assertIn('.replace("\\r\\n", "\\n")', ics_src)
        self.assertIn('.replace("\\r", "\\n")', ics_src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_facility_reservation_approval_locks_facility_and_delete_blocks_paid(self):
        """update_reservation must lock facility FOR UPDATE in a transaction; delete_reservation must block paid."""
        src = self._read("api/app/calendar_mod.py")
        tree = ast.parse(src)
        upd_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "update_reservation")
        upd_src = ast.get_source_segment(src, upd_fn) or ""
        self.assertIn("conn.transaction()", upd_src)
        self.assertIn("reservable_facilities WHERE id = %s FOR UPDATE", upd_src)

        del_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "delete_reservation")
        del_src = ast.get_source_segment(src, del_fn) or ""
        self.assertIn("FOR UPDATE", del_src)
        self.assertIn('raise HTTPException(status_code=409, detail="Cannot delete a paid reservation")', del_src)

    def test_public_endpoints_bound_query_params_and_validate_program_email(self):
        """Public calendar programs, complaints download, and unsubscribe must bound inputs."""
        cal_src = self._read("api/app/calendar_programs.py")
        self.assertIn('category: str = Query("", max_length=80)', cal_src)
        self.assertIn('registration_number: str = Query(..., min_length=3, max_length=64)', cal_src)
        self.assertIn("max_length=254", cal_src)
        self.assertIn("validate_optional_email", cal_src)

        enf_src = self._read("api/app/complaints/enforcement.py")
        self.assertIn('complaint_number: str = Query("", max_length=64)', enf_src)
        self.assertIn("obj.read(MAX_COMPLAINT_DOC_BYTES + 1)", enf_src)
        self.assertNotIn("raw = obj.read()", enf_src)

        sub_src = self._read("api/app/subscriptions.py")
        self.assertIn('token: str = Query(..., min_length=8, max_length=128)', sub_src)


class SourceChecks4Tests(unittest.TestCase):
    def test_calendar_ics_download_sets_nosniff(self):
        src, tree = _parse("api/app/calendar_mod.py")
        fn = _get_func(tree, "download_event_ics")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("X-Content-Type-Options", fn_src)
        self.assertIn("nosniff", fn_src)

    def test_calendar_mod_gates_agendas_on_public_card(self):
        src, tree = _parse_file("calendar_mod.py")
        pub_src = ast.get_source_segment(src, _find_func(tree, "get_public_calendar")) or ""
        ics_src = ast.get_source_segment(src, _find_func(tree, "download_event_ics")) or ""
        self.assertIn('is_public_card_enabled("agendas")', pub_src)
        self.assertIn('is_public_card_enabled("agendas")', ics_src)

    def test_calendar_facility_and_program_delete_static(self):
        fac_src = _func_source("api/app/calendar_mod.py", "delete_facility")
        self.assertIn("conn.transaction()", fac_src)
        self.assertIn("FROM reservable_facilities WHERE id = %s FOR UPDATE", fac_src)
        self.assertIn("FROM facility_reservations", fac_src)
        self.assertIn("LOWER(payment_status) = 'paid'", fac_src)
        self.assertIn("409", fac_src)

        prog_src = _func_source("api/app/calendar_programs.py", "delete_program")
        self.assertIn("conn.transaction()", prog_src)
        self.assertIn("FROM recreation_programs WHERE id = %s FOR UPDATE", prog_src)
        self.assertIn("FROM program_registrations", prog_src)
        self.assertIn("LOWER(payment_status) = 'paid'", prog_src)
        self.assertIn("409", prog_src)

    def test_reservation_update_locks_facility_before_reservation(self):
        upd_src = _func_source("api/app/calendar_mod.py", "update_reservation")
        fac_lock = upd_src.index("FROM reservable_facilities WHERE id = %s FOR UPDATE")
        res_lock = upd_src.index("FROM facility_reservations WHERE id = %s FOR UPDATE")
        self.assertLess(fac_lock, res_lock, "Must lock parent reservable_facilities before child facility_reservations")

    def test_program_registration_update_and_delete_lock_program_before_registration(self):
        for fn in ("update_program_registration", "delete_program_registration"):
            src = _func_source("api/app/calendar_programs.py", fn)
            prog_lock = src.index("FROM recreation_programs WHERE id = %s FOR UPDATE")
            reg_lock = src.index("FROM program_registrations WHERE id = %s FOR UPDATE")
            self.assertLess(
                prog_lock,
                reg_lock,
                f"{fn} must lock parent recreation_programs before child program_registrations",
            )

    def test_tenancy_pages_forms_and_calendar_mutations_record_audit_static(self):
        expected = [
            ("api/app/tenancy.py", "create_tenant", "tenant.create"),
            ("api/app/tenancy.py", "update_tenant", "tenant.update"),
            ("api/app/pages.py", "update_quick_link", "pages.quick_link_update"),
            ("api/app/pages.py", "delete_quick_link", "pages.quick_link_delete"),
            ("api/app/forms.py", "update_submission", "form.submission_update"),
            ("api/app/calendar_mod.py", "create_facility", "calendar.facility_create"),
            ("api/app/calendar_mod.py", "update_facility", "calendar.facility_update"),
            ("api/app/calendar_mod.py", "delete_facility", "calendar.facility_delete"),
            ("api/app/calendar_mod.py", "update_reservation", "calendar.reservation_update"),
            ("api/app/calendar_mod.py", "delete_reservation", "calendar.reservation_delete"),
        ]
        for rel_path, fn_name, action in expected:
            fn_src = _func_source(rel_path, fn_name)
            self.assertIn("record_audit(", fn_src, f"{fn_name} missing record_audit")
            self.assertIn(f'"{action}"', fn_src, f"{fn_name} missing action {action}")

    def test_calendar_programs_waitlist_cap(self):
        src = (ROOT / "api" / "app" / "calendar_programs.py").read_text(encoding="utf-8")
        self.assertIn("waitlist_cap = max(50, capacity * 2)", src)
        self.assertIn("Program waitlist is full", src)
