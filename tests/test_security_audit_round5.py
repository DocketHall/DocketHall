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

"""Regression tests and whole-repo structural invariants for Round 5 security fixes."""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_APP = ROOT / "api" / "app"


class SecurityAuditRound5Tests(unittest.TestCase):
    def test_round5_security_audit_static_guards(self):
        # 1. Codification inline images are tenant-scoped & PDF redirect host-restricted
        codif_src = (API_APP / "codification" / "routes.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(codif_src.count("tenant_object_key("), 4)
        self.assertIn("CODIFICATION_ALLOWED_PDF_HOSTS", codif_src)
        self.assertIn("if target_host and target_host in allowed_hosts:", codif_src)

        # 2. Public search & share-card respect public card toggles and visibility windows
        search_src = (API_APP / "search.py").read_text(encoding="utf-8")
        for card in ("pages", "notices", "blog", "forms", "directory", "agendas", "codification", "records", "calendar", "permits"):
            self.assertIn(f'is_public_card_enabled("{card}")', search_src)
        share_card_block = search_src.split("def public_share_card", 1)[1]
        self.assertIn("c.is_public = TRUE", share_card_block)
        self.assertIn("p.publish_at <= now()", share_card_block)
        self.assertIn("expires_at >= {CITY_TODAY_SQL}", share_card_block)

        # 3. Blog RSS feed enforces blog public card toggle & uses psycopg.sql
        blog_pub = (API_APP / "blog" / "public.py").read_text(encoding="utf-8")
        rss_block = blog_pub.split('@router.get("/rss.xml"', 1)[1][:300]
        self.assertIn('require_public_card_enabled("blog")', rss_block)
        self.assertNotIn("f\"SELECT p.title", blog_pub)

        # 4. Unauthenticated Stripe checkout requires matching reference_number & subtracts amount_paid
        stripe_src = (API_APP / "payments" / "stripe_routes.py").read_text(encoding="utf-8")
        self.assertIn('reference_number: str = Field(default="", max_length=64)', stripe_src)
        self.assertGreaterEqual(stripe_src.count("hmac.compare_digest("), 3)
        self.assertIn("_parse_cents(row[5]) - _parse_cents(row[7])", stripe_src)

        # Frontend checkout callers send reference_number
        pay_bills_jsx = (ROOT / "web" / "src" / "public" / "PayBillsPublicTab.jsx").read_text(encoding="utf-8")
        self.assertIn("reference_number: bill.reference_number", pay_bills_jsx)
        checkout_js = (ROOT / "web" / "src" / "public" / "publicJson.js").read_text(encoding="utf-8")
        self.assertIn("reference_number: referenceNumber", checkout_js)
        programs_jsx = (ROOT / "web" / "src" / "public" / "ProgramsPublicSection.jsx").read_text(encoding="utf-8")
        self.assertIn("startCheckout('program_registration', reg.id, reg.registration_number)", programs_jsx)
        cal_jsx = (ROOT / "web" / "src" / "public" / "CalendarPublicTab.jsx").read_text(encoding="utf-8")
        self.assertIn("startCheckout('reservation', resLookupRes.id, resLookupRes.reservation_number)", cal_jsx)

        # 5. Backup archive scrubs integration/webhook secrets & includes tenant-scoped codification images
        backup_src = (API_APP / "backup" / "archive.py").read_text(encoding="utf-8")
        self.assertIn("_strip_secret_config_keys(", backup_src)
        self.assertIn('tname == "outbound_webhooks"', backup_src)
        self.assertIn('tenant_object_key(f"codification/images/{sid}/")', backup_src)

        # 6. Utility tax certification PDF escapes HTML/XML markup in PDF/UA template
        util_src = (API_APP / "utilities.py").read_text(encoding="utf-8")
        tax_pdf_block = util_src.split("def export_tax_certification_pdf", 1)[1].split("def mark_tax_certification_applied", 1)[0]
        self.assertIn("from .pdf_ua import data_table_html, esc, render_pdf_ua", tax_pdf_block)
        self.assertIn("esc(util_name)", tax_pdf_block)
        self.assertIn("esc(county)", tax_pdf_block)
        self.assertIn("data_table_html(headers, rows)", tax_pdf_block)

        # 7. META_API_KEY supports *_FILE secret loading
        providers_src = (API_APP / "ai_assistant" / "providers.py").read_text(encoding="utf-8")
        self.assertIn('_read_env_or_file("META_API_KEY")', providers_src)
        self.assertNotIn('os.environ.get("META_API_KEY")', providers_src)

        # 8. Complaint settings route gates public access by complaints card or staff permission
        comp_pub = (API_APP / "complaints" / "public.py").read_text(encoding="utf-8")
        settings_block = comp_pub.split("def get_complaint_settings", 1)[1].split("def update_complaint_settings", 1)[0]
        self.assertIn('is_public_card_enabled("complaints")', settings_block)
        self.assertIn('has_permission(user, "complaints.manage")', settings_block)

        # 9. pdf_and_reconciliation.py has single _render_utility_statement_pdf & uses psycopg.sql
        pdf_rec = (API_APP / "payments" / "pdf_and_reconciliation.py").read_text(encoding="utf-8")
        self.assertEqual(pdf_rec.count("def _render_utility_statement_pdf("), 1)
        self.assertNotIn("f\"WHERE {' AND '.join(p_clauses)}", pdf_rec)

    def test_invariant_no_duplicate_top_level_functions(self):
        """Catch accidentally shadowed top-level function definitions across api/app."""
        duplicates: list[str] = []
        for path in sorted(API_APP.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            seen: set[str] = set()
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.name in seen:
                        duplicates.append(f"{path.relative_to(ROOT)}:{node.lineno} duplicate def {node.name}")
                    seen.add(node.name)
        self.assertEqual(duplicates, [], f"Duplicate top-level functions found: {duplicates}")

    def test_invariant_storage_uploads_are_tenant_scoped(self):
        """Every module calling put_object() must import/use tenant_object_key (except core storage/backup)."""
        exempt = {
            "api/app/storage.py",
            "api/app/backup/archive.py",
            "api/app/backup/offsite_and_demo.py",
        }
        violations: list[str] = []
        for path in sorted(API_APP.rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel in exempt:
                continue
            src = path.read_text(encoding="utf-8")
            if "put_object(" in src and "tenant_object_key" not in src and "get_current_tenant_slug" not in src:
                violations.append(rel)
        self.assertEqual(
            violations,
            [],
            f"Modules calling put_object() without tenant_object_key: {violations}",
        )


if __name__ == "__main__":
    unittest.main()
