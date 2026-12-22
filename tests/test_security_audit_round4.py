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

"""Regression tests for Round 4 security & permission audit fixes."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SecurityAuditRound4StaticTests(unittest.TestCase):
    def test_round4_security_audit_static_guards(self):
        # 1. AI Assistant blocks applicant & read_only; hidden in CoreShell
        ai_routes = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn('("read_only", "applicant")', ai_routes)
        core_shell = (ROOT / "web" / "src" / "core" / "CoreShell.jsx").read_text(encoding="utf-8")
        self.assertIn("me.role !== 'read_only' && me.role !== 'applicant'", core_shell)

        # 2. AI permit/complaint creation records ownership & proper intake_channel
        # by calling the REST functions, which do both
        rest = (ROOT / "api" / "app" / "ai_assistant" / "rest_actions.py").read_text(encoding="utf-8")
        self.assertIn("create_permit(\n        PermitCreateIn(", rest)
        self.assertIn("file_complaint(\n        ComplaintCreateIn(", rest)
        self.assertIn('intake_channel="oral" if has_permission(user, "complaints.manage") else "written"', rest)

        # 3. AI search_agendas restricts drafts to agendas.manage
        exec_ag = (ROOT / "api" / "app" / "ai_assistant" / "exec_agendas_cms.py").read_text(encoding="utf-8")
        self.assertIn('can_see_drafts = has_permission(user, "agendas.manage")', exec_ag)
        self.assertNotIn('has_permission(user, "agendas.submit")', exec_ag)

        # 4. AI exec_admin bill-type permissions & user role update safeguards
        exec_admin = (ROOT / "api" / "app" / "ai_tools_ext" / "exec_admin.py").read_text(encoding="utf-8")
        self.assertIn(
            'req_perm = "utilities.manage" if existing[1] == "utility" else ("citations.manage" if existing[1] == "citation" else "settings.manage")',
            exec_admin,
        )
        self.assertIn("if is_demo_mode():", exec_admin)
        self.assertIn("permissions = '[]'::jsonb", exec_admin)
        self.assertIn("DELETE FROM sessions WHERE user_id = %s", exec_admin)
        self.assertIn("Cannot disable the last active administrator", exec_admin)

        # 5. Backup snapshot download requires infra admin
        offsite = (ROOT / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        dl_block = offsite.split('@router.get("/snapshots/download")', 1)[1].split("def ", 1)[1][:200]
        self.assertIn("Depends(require_infra_admin)", dl_block)

        # 6. Survey lookup ownership & parcel PII redaction for non-managers
        perm_docs = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn("up.applicant_user_id = %s", perm_docs)
        perm_imp = (ROOT / "api" / "app" / "permits" / "imports_and_contractors.py").read_text(encoding="utf-8")
        self.assertIn('"owner_name": r[5] if is_mgr else ""', perm_imp)
        self.assertIn('"notes": r[9] if is_mgr else ""', perm_imp)

        # 7. Public bill lookup uses an explicit allowlist (excluding mailing_address_line1 / line2)
        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertIn("_PUBLIC_SAFE_META_KEYS", bills_src)
        self.assertNotIn('"mailing_address_line1"', bills_src)
        self.assertNotIn('"mailing_address_line2"', bills_src)

        # 8. SLA alerts scoped to caller's permitted modules
        sla_src = (ROOT / "api" / "app" / "sla.py").read_text(encoding="utf-8")
        self.assertIn("allowed_modules: set[str] | None = None", sla_src)
        self.assertIn("evaluate_sla_alerts(conn, allowed_modules=allowed_modules)", sla_src)

        # 9. Public card toggles on agendas speakers/live-board, calendar programs, codification PDF/images
        spk_src = (ROOT / "api" / "app" / "agendas" / "speakers_and_board.py").read_text(encoding="utf-8")
        self.assertEqual(spk_src.count('require_public_card_enabled("agendas")'), 3)
        prog_src = (ROOT / "api" / "app" / "calendar_programs.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(prog_src.count('require_public_card_enabled("calendar")'), 3)
        codif_src = (ROOT / "api" / "app" / "codification" / "routes.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(codif_src.count('is_public_card_enabled("codification")'), 2)

        # 10. Docs auth & PDF check/remediate staff-only gate
        docs_src = (ROOT / "api" / "app" / "docs.py").read_text(encoding="utf-8")
        self.assertIn('if not user:\n        raise HTTPException(status_code=401, detail="Not authenticated")', docs_src)
        for rel in ("api/app/pdf_check.py", "api/app/pdf_remediate.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('require_permission("agendas.manage", "settings.manage")', src)

        # 11. PdfAccessibilityPage avoids dangerouslySetInnerHTML
        pdf_page = (ROOT / "web" / "src" / "core" / "PdfAccessibilityPage.jsx").read_text(encoding="utf-8")
        self.assertNotIn("dangerouslySetInnerHTML", pdf_page)
        pdf_rem = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn('"pages": structured_pages', pdf_rem)

        # 12. Demo compose hardening, my_account staff roles, notifications synthetic user guard
        demo_compose = (ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8")
        self.assertGreaterEqual(demo_compose.count("no-new-privileges:true"), 3)
        self.assertGreaterEqual(demo_compose.count("cap_drop:"), 3)
        self.assertGreaterEqual(demo_compose.count("read_only: true"), 2)

        my_acct = (ROOT / "api" / "app" / "my_account.py").read_text(encoding="utf-8")
        self.assertIn('can_match_email = bool(user.get("email_verified"))', my_acct)
        self.assertNotIn('("admin", "clerk", "staff", "inspector")', my_acct)

        notif_src = (ROOT / "api" / "app" / "notifications.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(notif_src.count('if uid <= 0 or user.get("is_platform_support"):'), 2)
