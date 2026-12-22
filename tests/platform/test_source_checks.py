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
import re
import unittest

from tests.support.paths import REPO

ROOT = REPO

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

API_APP_2 = ROOT / "api" / "app"

REPO_ROOT = REPO

API_DIR = REPO_ROOT / "api"

def _func_block(src: str, def_prefix: str, length: int = 350) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

def _func_block_2(src: str, def_prefix: str, length: int = 900) -> str:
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

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _func_node(rel_path: str, func_name: str) -> ast.AST:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    node = _func_node(rel_path, func_name)
    return ast.get_source_segment(src, node) or ""

ROOT_2 = REPO


class SourceChecksTests(unittest.TestCase):
    def test_followup_security_static_guards(self):
        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("contextvars.copy_context()", integ_src)

        main_src = (ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"/api/utilities/mail-webhook"', main_src)
        self.assertNotIn('request.cookies.get("session")', main_src)
        self.assertIn("request.cookies.get(auth.SESSION_COOKIE)", main_src)

        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertNotIn("meta = dict(r[23])", bills_src)
        self.assertIn("meta = dict(r[24])", bills_src)

        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertNotIn("NET_BIND_SERVICE", stack)
        self.assertIn("target: 8080", stack)
        self.assertIn("cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, SETUID, SETGID]", stack)

        demo_headers = (ROOT / "web" / "security_headers.demo.conf").read_text(encoding="utf-8")
        self.assertIn("Strict-Transport-Security $hsts_header", demo_headers)
        self.assertIn("object-src 'none'", demo_headers)
        self.assertIn("base-uri 'self'", demo_headers)
        self.assertIn("form-action 'self'", demo_headers)

        for rel in ("web/nginx.conf", "web/nginx.demo.conf"):
            conf = (ROOT / rel).read_text(encoding="utf-8")
            auth_block = conf.split("location = /_auth {", 1)[1].split("}", 1)[0]
            self.assertIn("proxy_set_header Host", auth_block)
            self.assertIn('proxy_set_header X-Tenant-Slug     "";', auth_block)

        obs_src = (ROOT / "api" / "app" / "observability.py").read_text(encoding="utf-8")
        self.assertIn("ssrf_safe_urlopen", obs_src)
        self.assertNotIn("urllib.request.urlopen(", obs_src)

        sub_src = (ROOT / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        self.assertIn("ssrf_safe_urlopen", sub_src)
        self.assertNotIn("_urlreq.urlopen(", sub_src)

        ten_src = (ROOT / "api" / "app" / "tenancy.py").read_text(encoding="utf-8")
        self.assertNotIn('f"CREATE SCHEMA IF NOT EXISTS {schema}"', ten_src)
        self.assertIn('sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema))', ten_src)

        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("Acquire::http::Pipeline-Depth=0", dockerfile)

    def test_round2_security_audit_static_guards(self):
        search_src = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        self.assertIn("get_app_base_url(request, require_configured=True)", search_src)
        self.assertNotIn('request.headers.get("x-forwarded-proto")', search_src)

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn('raw_proto in ("http", "https")', integ_src)
        self.assertIn('_read_env_or_file("SMTP_PASSWORD")', integ_src)

        for rel in ("api/app/agendas/backlog.py", "api/app/agendas/item_documents.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('_SAFE_NAME_RE.sub("_", raw_base)', src)
            self.assertNotIn('headers={"Content-Disposition": f\'{disp}; filename="{filename}"\'', src)

        civic_tabs = (ROOT / "web" / "src" / "public" / "CivicRecordsPublicTabs.jsx").read_text(encoding="utf-8")
        self.assertIn("isExternalHttpUrl(s.payment_url)", civic_tabs)
        self.assertIn("safeHttpUrl(s.fee_schedule_url)", civic_tabs)

        ai_helpers = (ROOT / "api" / "app" / "ai_assistant" / "tool_helpers.py").read_text(encoding="utf-8")
        self.assertIn("rate_limiter", ai_helpers)

        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        nginx_conf = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        for pat in (
            "agendas/public/[0-9]+/(comments|speakers)",
            "calendar/programs/[0-9]+/register",
            "gallery/public/photos/[0-9]+/like",
            "ai/public/command",
            "location = /api/ai/public/command/stream",
        ):
            self.assertIn(pat, nginx_conf)

        archive_src = (ROOT / "api" / "app" / "backup" / "archive.py").read_text(encoding="utf-8")
        self.assertNotIn('f"TRUNCATE TABLE {', archive_src)
        self.assertIn('sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE")', archive_src)

        upgrade_src = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertIn("${CIVICDESK_VERIFY_GIT_SIG:-true}", upgrade_src)

        ten_src = (ROOT / "api" / "app" / "tenancy.py").read_text(encoding="utf-8")
        self.assertIn('_read_env_or_file("PLATFORM_ADMIN_TOKEN")', ten_src)

        prov_src = (ROOT / "api" / "app" / "ai_assistant" / "providers.py").read_text(encoding="utf-8")
        self.assertIn('_read_env_or_file("GEMINI_API_KEY")', prov_src)

        stack_src = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        for var in (
            "PLATFORM_ADMIN_TOKEN_FILE:",
            "SESSION_SECRET_FILE:",
            "SMTP_PASSWORD_FILE:",
            "GEMINI_API_KEY_FILE:",
            "PLATFORM_SUPPORT_PASSWORD_FILE:",
        ):
            self.assertIn(var, stack_src)

    def test_round3_security_audit_static_guards(self):
        rtc_src = (ROOT / "web" / "src" / "core" / "RichTextContent.jsx").read_text(encoding="utf-8")
        self.assertEqual(rtc_src.count("s.startsWith('//')"), 2)

        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        self.assertIn("raw_fname = os.path.basename(", notices_src)
        self.assertIn('re.sub(r"[^A-Za-z0-9._-]+", "_", raw_fname).strip("._")', notices_src)

        util_src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn('re.sub(r"[^A-Za-z0-9._-]+", "_", batch_id.strip()).strip("._") or "batch"', util_src)
        self.assertIn('_read_env_or_file("PRINT_MAIL_WEBHOOK_SECRET")', util_src)

        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        demo_nginx = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        for pat in (
            "agendas/public/[0-9]+/(comments|speakers)",
            "calendar/programs/[0-9]+/register",
            "gallery/public/photos/[0-9]+/like",
            "ai/public/command",
            "location = /api/ai/public/command/stream",
        ):
            self.assertIn(pat, demo_nginx)

        pdf_rem = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertNotIn("f\"UPDATE {target['size_table']}", pdf_rem)
        self.assertIn('sql.SQL("UPDATE {} SET {} = %s, size_bytes = %s, sha256 = %s WHERE id = %s").format(', pdf_rem)

        sso_src = (ROOT / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        self.assertNotIn("_OIDC_STATES", sso_src)
        self.assertNotIn("_STATE_LOCK", sso_src)
        self.assertIn('claims.get("nbf") is not None', sso_src)
        self.assertGreaterEqual(sso_src.count("delete_cookie(_STATE_COOKIE"), 3)

    def test_no_unbounded_storage_or_http_read_calls(self):
        """No route or service helper under api/app should call bare .read() on storage or HTTP streams."""
        allowed = {
            "api/app/auth.py",     # local secret file read
            "api/app/db.py",       # local secret file read
            "api/app/storage.py",  # S3ObjectResponse.read() wrapper itself
        }
        offenders: list[str] = []
        for path in sorted(API_APP.rglob("*.py")):
            rel = str(path.relative_to(ROOT))
            if rel in allowed:
                continue
            for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if ".read()" in stripped:
                    offenders.append(f"{rel}:{idx}: {stripped}")
        self.assertEqual(offenders, [], f"Unbounded .read() calls found: {offenders}")

    def test_pdf_and_asset_responses_set_nosniff_and_private_cache_headers(self):
        packets_src = (API_APP / "agendas" / "packets_and_comments.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(packets_src.count('"X-Content-Type-Options": "nosniff"'), 2)
        self.assertGreaterEqual(packets_src.count('else "private, no-store"'), 2)

        forms_src = (API_APP / "forms.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', forms_src)

        backlog_src = (API_APP / "agendas" / "backlog.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', backlog_src)
        self.assertIn('"Cache-Control": "private, no-store"', backlog_src)

        item_docs_src = (API_APP / "agendas" / "item_documents.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', item_docs_src)

        prefs_src = (API_APP / "agendas" / "preferences.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(prefs_src.count('"X-Content-Type-Options": "nosniff"'), 2)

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

    def test_round5_security_audit_static_guards(self):
        # 1. Codification inline images are tenant-scoped & PDF redirect host-restricted
        codif_src = (API_APP_2 / "codification" / "routes.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(codif_src.count("tenant_object_key("), 4)
        self.assertIn("CODIFICATION_ALLOWED_PDF_HOSTS", codif_src)
        self.assertIn("if target_host and target_host in allowed_hosts:", codif_src)

        # 2. Public search & share-card respect public card toggles and visibility windows
        search_src = (API_APP_2 / "search.py").read_text(encoding="utf-8")
        for card in ("pages", "notices", "blog", "forms", "directory", "agendas", "codification", "records", "calendar", "permits"):
            self.assertIn(f'is_public_card_enabled("{card}")', search_src)
        share_card_block = search_src.split("def public_share_card", 1)[1]
        self.assertIn("c.is_public = TRUE", share_card_block)
        self.assertIn("p.publish_at <= now()", share_card_block)
        self.assertIn("expires_at >= {CITY_TODAY_SQL}", share_card_block)

        # 3. Blog RSS feed enforces blog public card toggle & uses psycopg.sql
        blog_pub = (API_APP_2 / "blog" / "public.py").read_text(encoding="utf-8")
        rss_block = blog_pub.split('@router.get("/rss.xml"', 1)[1][:300]
        self.assertIn('require_public_card_enabled("blog")', rss_block)
        self.assertNotIn("f\"SELECT p.title", blog_pub)

        # 4. Unauthenticated Stripe checkout requires matching reference_number & subtracts amount_paid
        stripe_src = (API_APP_2 / "payments" / "stripe_routes.py").read_text(encoding="utf-8")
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
        backup_src = (API_APP_2 / "backup" / "archive.py").read_text(encoding="utf-8")
        self.assertIn("_strip_secret_config_keys(", backup_src)
        self.assertIn('tname == "outbound_webhooks"', backup_src)
        self.assertIn('tenant_object_key(f"codification/images/{sid}/")', backup_src)

        # 6. Utility tax certification PDF escapes HTML/XML markup in PDF/UA template
        util_src = (API_APP_2 / "utilities.py").read_text(encoding="utf-8")
        tax_pdf_block = util_src.split("def export_tax_certification_pdf", 1)[1].split("def mark_tax_certification_applied", 1)[0]
        self.assertIn("from .pdf_ua import data_table_html, esc, render_pdf_ua", tax_pdf_block)
        self.assertIn("esc(util_name)", tax_pdf_block)
        self.assertIn("esc(county)", tax_pdf_block)
        self.assertIn("data_table_html(headers, rows)", tax_pdf_block)

        # 7. META_API_KEY supports *_FILE secret loading
        providers_src = (API_APP_2 / "ai_assistant" / "providers.py").read_text(encoding="utf-8")
        self.assertIn('_read_env_or_file("META_API_KEY")', providers_src)
        self.assertNotIn('os.environ.get("META_API_KEY")', providers_src)

        # 8. Complaint settings route gates public access by complaints card or staff permission
        comp_pub = (API_APP_2 / "complaints" / "public.py").read_text(encoding="utf-8")
        settings_block = comp_pub.split("def get_complaint_settings", 1)[1].split("def update_complaint_settings", 1)[0]
        self.assertIn('is_public_card_enabled("complaints")', settings_block)
        self.assertIn('has_permission(user, "complaints.manage")', settings_block)

        # 9. pdf_and_reconciliation.py has single _render_utility_statement_pdf & uses psycopg.sql
        pdf_rec = (API_APP_2 / "payments" / "pdf_and_reconciliation.py").read_text(encoding="utf-8")
        self.assertEqual(pdf_rec.count("def _render_utility_statement_pdf("), 1)
        self.assertNotIn("f\"WHERE {' AND '.join(p_clauses)}", pdf_rec)

    def test_invariant_storage_uploads_are_tenant_scoped(self):
        """Every module calling put_object() must import/use tenant_object_key (except core storage/backup)."""
        exempt = {
            "api/app/storage.py",
            "api/app/backup/archive.py",
            "api/app/backup/offsite_and_demo.py",
        }
        violations: list[str] = []
        for path in sorted(API_APP_2.rglob("*.py")):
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

    def test_round6_static_guards(self):
        notif_src = (API_APP / "notifications.py").read_text(encoding="utf-8")
        self.assertIn('auth.has_permission(user, "complaints.view_private")', notif_src)
        self.assertIn("is_anonymous", notif_src)

        integ_src = (API_APP / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("def _validate_smtp_host(", integ_src)
        self.assertIn("if not has_default_perm:\n        return False", integ_src)
        self.assertIn('def test_email_config(body: EmailTestIn, admin: dict = Depends(require_infra_admin)):', integ_src)

        backup_src = (API_APP / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        self.assertIn("_validate_and_resolve_public_url(s3_ep, resolve_dns=True)", backup_src)

        gallery_src = (API_APP / "gallery.py").read_text(encoding="utf-8")
        self.assertIn('for card in ("gallery", "blog", "pages")', gallery_src)

        blog_pub_src = (API_APP / "blog" / "public.py").read_text(encoding="utf-8")
        self.assertIn("from ..storage import get_object_or_404", blog_pub_src)
        self.assertNotIn("from .storage import get_object_or_404", blog_pub_src)
        self.assertIn('"X-Content-Type-Options": "nosniff"', blog_pub_src)

        vps_src = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertNotIn("chrislusf/seaweedfs:latest", vps_src)
        self.assertIn("chrislusf/seaweedfs:3.79", vps_src)

    def test_invariant_sensitive_modules_require_configured_base_url(self):
        """Auth, SSO, subscriptions, payments, and integrations must require configured base URL."""
        targets = (
            "api/app/sso.py",
            "api/app/auth.py",
            "api/app/subscriptions.py",
            "api/app/payments/stripe_routes.py",
            "api/app/integrations.py",
        )
        for rel in targets:
            src = (ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                if name != "get_app_base_url":
                    continue
                has_req = any(
                    kw.arg == "require_configured"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
                self.assertTrue(
                    has_req,
                    f"{rel}:{node.lineno} calls get_app_base_url() without require_configured=True",
                )

    def test_round7_static_guards(self):
        item_docs = (API_APP / "agendas" / "item_documents.py").read_text(encoding="utf-8")
        adopt_block = item_docs.split("def adopt_ordinance_to_code(", 1)[1].split("class ArchiveToRecordsIn", 1)[0]
        self.assertIn('has_permission(user, "codification.manage")', adopt_block)
        archive_block = item_docs.split("def archive_agenda_item_to_records(", 1)[1].split("def update_document(", 1)[0]
        self.assertIn('has_permission(user, "records.manage")', archive_block)

        storage_admin = (API_APP / "backup" / "storage_admin.py").read_text(encoding="utf-8")
        collect_block = storage_admin.split("def _collect_referenced_keys(", 1)[1].split("def _strip_tenant_prefix(", 1)[0]
        self.assertGreaterEqual(collect_block.count("tenant_object_key(raw_key)"), 2)

        stripe_src = (API_APP / "payments" / "stripe_routes.py").read_text(encoding="utf-8")
        webhook_block = stripe_src.split("async def stripe_webhook(", 1)[1]
        self.assertIn("resolve_active_tenant_by_slug(raw_slug)", webhook_block)

        notices_src = (API_APP / "notices.py").read_text(encoding="utf-8")
        upload_block = notices_src.split("async def upload_notice_attachment(", 1)[1].split("def download_notice_attachment(", 1)[0]
        self.assertIn("validate_document_upload(", upload_block)
        storage_src = (API_APP / "storage.py").read_text(encoding="utf-8")
        self.assertIn('raw.startswith(b"%PDF-")', storage_src)
        self.assertIn('raw.startswith(b"\\x89PNG\\r\\n\\x1a\\n")', storage_src)
        self.assertIn('raw.startswith(b"\\xff\\xd8\\xff")', storage_src)

        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        nginx_src = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        self.assertIn("records/requests/public-download/[^/]+", nginx_src)
        records_src = (API_APP / "records.py").read_text(encoding="utf-8")
        self.assertIn("secrets.token_hex(6).upper()", records_src)

    def test_service_worker_skips_no_store_and_redirects_and_purges_stale_caches(self) -> None:
        sw = (ROOT / "web" / "public" / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("['/app', '/app/field-inspector']", sw)
        self.assertIn("!res.redirected", sw)
        self.assertIn("no-store", sw)
        self.assertIn("caches.keys()", sw)
        self.assertIn("caches.delete(k)", sw)

    def test_round111_secret_encryption_and_decryption_consistency(self) -> None:
        subs_src = (ROOT / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        self.assertIn('app_pw = decrypt_secret((row[1] or "").strip())', subs_src)

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("(encrypt_secret(smtp_pass), smtp_email, Jsonb(cfg_seed))", integ_src)
        self.assertIn('key_to_test = decrypt_secret((row[0] or "").strip()) if row else ""', integ_src)

        my_acct_src = (ROOT / "api" / "app" / "my_account.py").read_text(encoding="utf-8")
        self.assertIn('decrypt_secret(stripe_row[1] or "").strip()', my_acct_src)

    def test_csv_and_report_exports_enforce_sql_limit(self) -> None:
        forms_src = (ROOT / "api" / "app" / "forms.py").read_text(encoding="utf-8")
        idx = forms_src.index("def export_submissions_csv(")
        self.assertIn("LIMIT 10000", forms_src[idx : idx + 2000])

        permits_src = (ROOT / "api" / "app" / "permits" / "routes.py").read_text(encoding="utf-8")
        idx = permits_src.index("def export_permits_csv(")
        export_body = permits_src[idx : idx + 3500]
        self.assertIn("LIMIT 10000", export_body)
        self.assertNotIn("list_permits(", export_body)

        reports_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        for fn_name in ("def _build_assessor_rows(", "def _build_inspector_rows("):
            idx = reports_src.index(fn_name)
            self.assertIn("LIMIT 10000", reports_src[idx : idx + 2500])

    def test_public_and_report_query_params_have_bounds(self) -> None:
        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        for fn_name in ("def list_public_notices(", "def list_all_notices("):
            idx = notices_src.index(fn_name)
            sig = notices_src[idx : idx + 450]
            self.assertIn("max_length=", sig)

        renewals_src = (ROOT / "api" / "app" / "permits" / "fees_and_renewals.py").read_text(encoding="utf-8")
        idx = renewals_src.index("def list_upcoming_renewals(")
        self.assertIn("le=365", renewals_src[idx : idx + 350])

        reports_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        for fn_name in (
            "def get_assessor_report(",
            "def export_assessor_report_csv(",
            "def export_assessor_report_pdf(",
            "def get_inspector_report(",
            "def export_inspector_report_csv(",
            "def export_inspector_report_pdf(",
        ):
            idx = reports_src.index(fn_name)
            self.assertIn("max_length=", reports_src[idx : idx + 400])

    def test_updates_status_write_uses_o_nofollow(self) -> None:
        updates_src = (ROOT / "api" / "app" / "updates.py").read_text(encoding="utf-8")
        self.assertIn("O_NOFOLLOW", updates_src)

    def test_nginx_gates_internal_assets_and_rate_limits_public_routes(self) -> None:
        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        prod = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        demo = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )

        for name, cfg in (("web/nginx.conf", prod), ("web/nginx.demo.conf", demo)):
            self.assertIn("location ^~ /assets/app/", cfg, f"{name} missing /assets/app/ location")
            app_idx = cfg.index("location ^~ /assets/app/")
            pub_idx = cfg.index("location ^~ /assets/ {")
            self.assertLess(app_idx, pub_idx, f"{name} must place /assets/app/ before /assets/")
            block = cfg[app_idx : app_idx + 250]
            self.assertIn("auth_request /_auth;", block, f"{name} /assets/app/ missing auth_request")

            for endpoint in (
                "permits/public/lookup",
                "public/search",
                "public/transparency",
                "public/performance",
                "utilities/accounts/apply",
                "complaints/documents/[0-9]+/download",
            ):
                self.assertIn(endpoint, cfg, f"{name} missing rate-limit entry for {endpoint}")

        vite_cfg = (ROOT / "web" / "vite.config.js").read_text(encoding="utf-8")
        self.assertIn("assets/app/", vite_cfg)

    def test_document_upload_routes_validate_extensions_and_magic_bytes(self) -> None:
        complaints = (ROOT / "api" / "app" / "complaints" / "enforcement.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("validate_document_upload(", complaints)

        permits = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(permits.count("validate_document_upload("), 2)
        self.assertIn("ALLOWED_PERMIT_DOCUMENT_EXTS", permits)

    def test_demo_mode_guards_on_destructive_and_cms_endpoints(self) -> None:
        checks = [
            (
                ROOT / "api" / "app" / "complaints" / "enforcement.py",
                ["def delete_complaint("],
            ),
            (
                ROOT / "api" / "app" / "permits" / "documents.py",
                ["def delete_permit_document("],
            ),
            (
                ROOT / "api" / "app" / "pages.py",
                [
                    "def create_page(",
                    "def update_page(",
                    "def delete_page(",
                    "def create_quick_link(",
                    "def update_quick_link(",
                    "def delete_quick_link(",
                ],
            ),
            (
                ROOT / "api" / "app" / "calendar_mod.py",
                [
                    "def create_facility(",
                    "def update_facility(",
                    "def delete_facility(",
                    "def delete_reservation(",
                    "def create_calendar_event(",
                    "def update_calendar_event(",
                    "def delete_calendar_event(",
                ],
            ),
            (
                ROOT / "api" / "app" / "directory.py",
                [
                    "def delete_contact(",
                    "def delete_faq(",
                    "def delete_resource(",
                    "def delete_board_member(",
                    "def delete_location(",
                ],
            ),
        ]
        for path, funcs in checks:
            src = path.read_text(encoding="utf-8")
            for fn in funcs:
                self.assertIn(
                    "require_not_demo_mode(",
                    _func_block(src, fn),
                    f"Missing require_not_demo_mode in {path.name}:{fn}",
                )

    def test_demo_mode_guards_on_remaining_staff_delete_endpoints(self) -> None:
        checks = [
            (
                ROOT / "api" / "app" / "permits" / "imports_and_contractors.py",
                [
                    "def delete_parcel(",
                    "def delete_contractor(",
                    "def delete_contractor_document(",
                    "def delete_contractor_coi(",
                ],
            ),
            (
                ROOT / "api" / "app" / "records.py",
                [
                    "def delete_foia_request(",
                    "def delete_record(",
                    "def delete_record_file(",
                ],
            ),
            (
                ROOT / "api" / "app" / "blog" / "routes.py",
                [
                    "def delete_category(",
                    "def delete_category_image(",
                    "def delete_post(",
                    "def delete_post_image(",
                    "def delete_comment(",
                ],
            ),
        ]
        for path, funcs in checks:
            src = path.read_text(encoding="utf-8")
            for fn in funcs:
                self.assertIn(
                    "require_not_demo_mode(",
                    _func_block_2(src, fn, 350),
                    f"Missing require_not_demo_mode in {path.name}:{fn}",
                )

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

    def test_list_audit_log_searches_target_type(self):
        src, tree = _parse_file("audit.py")
        fn = _find_func(tree, "list_audit_log")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("target_type ILIKE %s", fn_src)

    def test_security_critical_record_audit_call_sites_use_5_args(self):
        critical_files = [
            "backup/storage_admin.py",
            "pdf_remediate.py",
            "webhooks.py",
            "sso.py",
            "updates.py",
            "payments/stripe_routes.py",
            "payments/bills.py",
        ]
        for rel in critical_files:
            _, tree = _parse_file(rel)
            calls = [
                n for n in ast.walk(tree)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "record_audit"
            ]
            self.assertGreater(len(calls), 0, f"Expected record_audit calls in {rel}")
            for call in calls:
                has_summary_kw = any(kw.arg == "summary" for kw in call.keywords)
                self.assertTrue(
                    len(call.args) >= 5 or has_summary_kw,
                    f"{rel}:{call.lineno} record_audit call has only {len(call.args)} positional args and no summary kwarg",
                )

    def test_send_for_review_and_watchers_exclude_non_staff_roles(self):
        src, tree = _parse_file("permits/workflow_and_inspections.py")
        for fn_name in ("send_permit_for_review", "update_permit_watchers"):
            fn = _find_func(tree, fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn(
                "role NOT IN ('applicant', 'read_only')",
                fn_src,
                f"{fn_name} must filter out applicant and read_only users",
            )

    def test_schema_has_scheduled_publish_at(self):
        src, _ = _parse_file("notices.py")
        self.assertIn("scheduled_publish_at TIMESTAMPTZ", src)
        self.assertIn("ADD COLUMN IF NOT EXISTS scheduled_publish_at TIMESTAMPTZ", src)

    def test_create_update_and_runner_use_scheduled_publish_at(self):
        src, tree = _parse_file("notices.py")

        create_fn = _find_func(tree, "create_notice")
        create_src = ast.get_source_segment(src, create_fn) or ""
        self.assertIn("scheduled_publish_at", create_src)
        self.assertIn("not body.is_published and pub_dt is not None", create_src)

        update_fn = _find_func(tree, "update_notice")
        update_src = ast.get_source_segment(src, update_fn) or ""
        self.assertIn("scheduled_publish_at = %s", update_src)
        self.assertIn("body.is_published is False", update_src)

        runner_fn = _find_func(tree, "run_scheduled_publishing")
        runner_src = ast.get_source_segment(src, runner_fn) or ""
        self.assertIn("scheduled_publish_at IS NOT NULL", runner_src)
        self.assertIn("scheduled_publish_at <= now()", runner_src)
        self.assertIn("scheduled_publish_at = NULL", runner_src)
        self.assertNotIn("publish_at IS NOT NULL AND publish_at <= now()", runner_src)

    def test_seed_legal_templates_has_demo_guard(self):
        src, tree = _parse_file("pages.py")
        fn = _find_func(tree, "seed_legal_templates")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

    def test_is_public_card_enabled_checks_module_enablement(self):
        src, tree = _parse_file("registry.py")
        self.assertIn("_PUBLIC_CARD_MODULES", src)
        fn_src = ast.get_source_segment(src, _find_func(tree, "is_public_card_enabled")) or ""
        self.assertIn("is_module_enabled(mod_id)", fn_src)

    def test_storage_reads_use_get_object_or_404(self):
        for rel_path, fn_names in (
            (
                "records.py",
                (
                    "download_public_file",
                    "_foia_file_response",
                    "download_record_file",
                    "check_record_file_compliance",
                ),
            ),
            ("agendas/packets_and_comments.py", ("_fetch_storage_bytes",)),
            ("pdf_remediate.py", ("_read_bounded_storage_pdf",)),
        ):
            src, tree = _parse_file(rel_path)
            for fn_name in fn_names:
                fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
                self.assertIn("get_object_or_404(", fn_src, f"{rel_path}:{fn_name} must use get_object_or_404")
                self.assertNotIn(".get_object(", fn_src, f"{rel_path}:{fn_name} must not call raw .get_object()")

    def test_run_retention_requires_infra_admin(self):
        src, tree = _parse_file("backup/offsite_and_demo.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "trigger_retention_policies")) or ""
        self.assertIn("Depends(require_infra_admin)", fn_src)
        self.assertNotIn('require_permission("settings.manage")', fn_src)

    def test_background_jobs_check_module_enablement_and_demo_mode(self):
        n_src, n_tree = _parse_file("notices.py")
        n_fn = ast.get_source_segment(n_src, _find_func(n_tree, "run_scheduled_publishing")) or ""
        self.assertIn('is_module_enabled("communications")', n_fn)

        a_src, a_tree = _parse_file("agendas/routes.py")
        a_fn = ast.get_source_segment(a_src, _find_func(a_tree, "run_scheduled_publishing")) or ""
        self.assertIn('is_module_enabled("agendas")', a_fn)

        c_src, c_tree = _parse_file("permits/compliance.py")
        c_fn = ast.get_source_segment(c_src, _find_func(c_tree, "run_daily_compliance_digest")) or ""
        self.assertIn('is_module_enabled("permits")', c_fn)

        r_src, r_tree = _parse_file("permits/fees_and_renewals.py")
        r_fn = ast.get_source_segment(r_src, _find_func(r_tree, "run_recurring_renewals")) or ""
        self.assertIn('is_module_enabled("permits")', r_fn)
        self.assertIn("is_demo_mode()", r_fn)

        b_src, b_tree = _parse_file("payments/bills.py")
        b_fn = ast.get_source_segment(b_src, _find_func(b_tree, "run_daily_late_fees_and_delinquency")) or ""
        self.assertIn("is_demo_mode()", b_fn)
        self.assertIn('is_module_enabled("utilities")', b_fn)
        self.assertIn('is_module_enabled("citations")', b_fn)
        self.assertIn("allowed_bill_types=enabled_bill_types", b_fn)
        self.assertIn("bill_type = ANY(%s)", b_fn)

        o_src, o_tree = _parse_file("backup/offsite_and_demo.py")
        off_fn = ast.get_source_segment(o_src, _find_func(o_tree, "run_scheduled_offsite_backup")) or ""
        ret_fn = ast.get_source_segment(o_src, _find_func(o_tree, "run_retention_policies")) or ""
        self.assertIn("is_demo_mode()", off_fn)
        self.assertIn("is_demo_mode()", ret_fn)

    def test_preferences_mutations_call_require_not_demo_mode(self):
        src, tree = _parse_file("agendas/preferences.py")
        for fn_name in (
            "update_general_preferences",
            "update_home_text",
            "upload_preferences_logo",
            "upload_preferences_hero",
            "delete_preferences_hero",
            "update_preferences",
        ):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src, f"{fn_name} missing require_not_demo_mode")

    def test_upload_handlers_call_require_not_demo_mode(self):
        targets = [
            ("agendas/backlog.py", "upload_backlog_document"),
            ("agendas/council_submissions.py", "upload_council_submission_document"),
            ("agendas/item_documents.py", "upload_document"),
            ("agendas/item_documents.py", "create_text_document"),
            ("agendas/packets_and_comments.py", "_upload_standalone_agenda_pdf"),
            ("permits/documents.py", "upload_permit_document"),
            ("permits/documents.py", "upload_historical_survey"),
            ("permits/imports_and_contractors.py", "_store_contractor_coi_doc"),
            ("notices.py", "upload_notice_attachment"),
            ("complaints/enforcement.py", "upload_complaint_document"),
            ("codification/routes.py", "upload_section_image"),
        ]
        for rel_path, fn_name in targets:
            src, tree = _parse_file(rel_path)
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src, f"{rel_path}:{fn_name} missing require_not_demo_mode")

    def test_agenda_item_mutation_routes_and_helpers_static(self):
        items_src, items_tree = _parse_file("agendas/items.py")
        for fn_name in ("reorder_items", "delete_item", "move_item", "move_item_to_backlog", "move_section"):
            fn_src = ast.get_source_segment(items_src, _find_func(items_tree, fn_name)) or ""
            self.assertIn("_require_agenda_not_finalized(conn, agenda_id)", fn_src, f"{fn_name} missing source finalized guard")

        helpers_src, helpers_tree = _parse_file("agendas/helpers.py")
        req_src = ast.get_source_segment(helpers_src, _find_func(helpers_tree, "_require_agenda_not_finalized")) or ""
        self.assertIn("_final_category_names(conn)", req_src)
        cat_src = ast.get_source_segment(helpers_src, _find_func(helpers_tree, "_final_category_names")) or ""
        self.assertIn('c.get("warn_on_leave")', cat_src)

        ai_ag_src, _ = _parse_file("ai_assistant/exec_agendas_cms.py")
        self.assertEqual(ai_ag_src.count('c.get("warn_on_leave") or c.get("is_final")'), 2)

    def test_demo_mode_guards_static(self):
        checks = [
            ("notices.py", "upload_notice_attachment", "require_not_demo_mode("),
            ("notices.py", "run_scheduled_publishing", "is_demo_mode()"),
            ("agendas/routes.py", "run_scheduled_publishing", "is_demo_mode()"),
            ("permits/compliance.py", "run_daily_compliance_digest", "is_demo_mode()"),
            ("permits/documents.py", "upload_permit_document", "require_not_demo_mode("),
            ("permits/documents.py", "upload_historical_survey", "require_not_demo_mode("),
            ("permits/imports_and_contractors.py", "self_register_contractor", "require_not_demo_mode("),
            ("permits/imports_and_contractors.py", "upload_contractor_coi", "require_not_demo_mode("),
            ("permits/imports_and_contractors.py", "upload_contractor_document", "require_not_demo_mode("),
        ]
        for rel_path, fn_name, needle in checks:
            src, tree = _parse_file(rel_path)
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn(needle, fn_src, f"{rel_path}:{fn_name} missing {needle}")

    def test_validation_locking_and_import_fix_static(self):
        rest_src, _ = _parse_file("ai_assistant/rest_actions.py")
        for source in (
            "from ..calendar_mod import ReservationPatch, update_reservation",
            "from ..complaints.routes import update_complaint",
            "from ..permits.imports_and_contractors import create_contractor",
            "from ..permits.imports_and_contractors import update_contractor",
        ):
            self.assertIn(source, rest_src)

        ic_src, ic_tree = _parse_file("permits/imports_and_contractors.py")
        for fn_name in ("import_contractors_csv", "import_historical_permits_csv"):
            fn_src = ast.get_source_segment(ic_src, _find_func(ic_tree, fn_name)) or ""
            self.assertIn("validate_optional_email(", fn_src, f"{fn_name} missing email validation")

        pac_src, pac_tree = _parse_file("agendas/packets_and_comments.py")
        comp_src = ast.get_source_segment(pac_src, _find_func(pac_tree, "check_agenda_document_pdf_compliance")) or ""
        self.assertIn("from .item_documents import view_document_as_pdf", comp_src)

    def test_payments_bills_static_locking(self):
        src, tree = _parse_file("payments/bills.py")

        del_src = ast.get_source_segment(src, _find_func(tree, "delete_bill")) or ""
        self.assertIn("FOR UPDATE", del_src)

        late_src = ast.get_source_segment(src, _find_func(tree, "_apply_late_fees_impl")) or ""
        self.assertIn("with conn.transaction():", late_src)
        self.assertIn("FOR UPDATE SKIP LOCKED", late_src)
        self.assertIn("AND late_fee_applied = FALSE", late_src)
        self.assertIn("RETURNING id", late_src)

    def test_upload_handlers_have_locking_and_orphan_cleanup_static(self):
        comp_src = _func_source("api/app/complaints/enforcement.py", "upload_complaint_document")
        self.assertIn("SELECT id FROM complaints WHERE id = %s FOR UPDATE", comp_src)
        self.assertIn("MAX_PUBLIC_COMPLAINT_DOCS", comp_src)
        self.assertIn("staged_object(", comp_src)

        for rel_path, fn_name, table in (
            ("api/app/blog/routes.py", "upload_category_image", "blog_categories"),
            ("api/app/blog/routes.py", "upload_post_image", "blog_posts"),
            ("api/app/records.py", "upload_foia_fulfillment_file", "public_records_requests"),
            ("api/app/notices.py", "upload_notice_attachment", "city_notices"),
            ("api/app/agendas/preferences.py", "upload_preferences_logo", "agenda_preferences"),
            ("api/app/agendas/preferences.py", "upload_preferences_hero", "agenda_preferences"),
        ):
            src = _func_source(rel_path, fn_name)
            self.assertIn("conn.transaction()", src, f"{fn_name} missing conn.transaction()")
            self.assertIn("FOR UPDATE", src, f"{fn_name} missing FOR UPDATE lock on {table}")
            self.assertIn("staged_object(", src, f"{fn_name} missing staged_object cleanup")

        perm_src = _func_source("api/app/permits/documents.py", "upload_permit_document")
        self.assertIn("conn.transaction()", perm_src)
        self.assertIn("staged_object(", perm_src)

    def test_parent_delete_and_child_upload_locking_static(self):
        del_rec = _func_source("api/app/records.py", "delete_record")
        self.assertIn("conn.transaction()", del_rec)
        self.assertIn("FROM repository_documents WHERE id = %s FOR UPDATE", del_rec)

        up_rec = _func_source("api/app/records.py", "upload_record_file")
        self.assertIn("conn.transaction()", up_rec)
        self.assertIn("SELECT id FROM repository_documents WHERE id = %s FOR SHARE", up_rec)
        self.assertIn("staged_object(", up_rec)

        del_cat = _func_source("api/app/blog/routes.py", "delete_category")
        self.assertIn("conn.transaction()", del_cat)
        self.assertIn("SELECT id, name, image_key FROM blog_categories WHERE id = %s FOR UPDATE", del_cat)

    def test_preferences_and_branding_mutations_record_audit_static(self):
        prefs_src = (REPO_ROOT_3 / "api/app/agendas/preferences.py").read_text(encoding="utf-8")
        self.assertIn("from ..audit import record_audit", prefs_src)

        expected = [
            ("api/app/agendas/preferences.py", "update_general_preferences", "branding.preferences_update"),
            ("api/app/agendas/preferences.py", "update_home_text", "branding.home_text_update"),
            ("api/app/agendas/preferences.py", "upload_preferences_logo", "branding.logo_upload"),
            ("api/app/agendas/preferences.py", "delete_preferences_logo", "branding.logo_delete"),
            ("api/app/agendas/preferences.py", "upload_preferences_hero", "branding.hero_upload"),
            ("api/app/agendas/preferences.py", "delete_preferences_hero", "branding.hero_delete"),
            ("api/app/agendas/preferences.py", "update_preferences", "agendas.preferences_update"),
        ]
        for rel_path, fn_name, action in expected:
            fn_src = _func_source(rel_path, fn_name)
            self.assertIn("record_audit(", fn_src, f"{fn_name} missing record_audit")
            self.assertIn(f'"{action}"', fn_src, f"{fn_name} missing action {action}")

        branding_fn = _func_source("api/app/branding.py", "update_branding_home_text")
        self.assertIn('actor=user["username"]', branding_fn)

    def test_create_tenant_inserts_before_schema_creation_with_unique_violation_409(self):
        src = _func_source_2("api/app/tenancy.py", "create_tenant")
        self.assertIn("with conn.transaction():", src)
        self.assertIn("except UniqueViolation:", src)
        self.assertIn("status_code=409", src)
        self.assertLess(
            src.index("INSERT INTO public.platform_tenants"),
            src.index("CREATE SCHEMA IF NOT EXISTS"),
        )

    def test_rate_limit_login_lockout_state_cleanup_uses_updated_at(self):
        src = (ROOT / "api" / "app" / "rate_limit.py").read_text(encoding="utf-8")
        self.assertIn("updated_at   DOUBLE PRECISION NOT NULL DEFAULT 0", src)
        self.assertIn("DELETE FROM public.login_lockout_state WHERE locked_until < %s AND updated_at < %s", src)
        self.assertIn("updated_at = EXCLUDED.updated_at", src)

    def test_six_record_audit_calls_use_five_arg_signature(self):
        rec_src = (ROOT_2 / "api" / "app" / "records.py").read_text(encoding="utf-8")
        self.assertIn('record_audit(user["username"], "records.foia_upload", "public_records_requests",', rec_src)
        self.assertIn('record_audit(user["username"], "records.foia_update", "public_records_requests",', rec_src)
        self.assertIn('record_audit(user["username"], "records.foia_delete", "public_records_requests",', rec_src)

        forms_src = (ROOT_2 / "api" / "app" / "forms.py").read_text(encoding="utf-8")
        self.assertIn('record_audit(user["username"], "form.create", "city_forms",', forms_src)
        self.assertIn('record_audit(user["username"], "form.update", "city_forms",', forms_src)
        self.assertIn('record_audit(user["username"], "form.delete", "city_forms",', forms_src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_inline_downloads_use_safe_inline_media_type(self):
        """Agenda, backlog, notice, and codification inline downloads must verify magic bytes."""
        for rel_path in (
            "api/app/agendas/item_documents.py",
            "api/app/agendas/backlog.py",
            "api/app/notices.py",
            "api/app/codification/routes.py",
        ):
            src = self._read(rel_path)
            self.assertIn(
                "safe_inline_media_type(",
                src,
                f"{rel_path} must use safe_inline_media_type() before inline rendering",
            )

    def test_db_pool_resets_search_path_after_intrans_or_inerror(self):
        """_TenantAwarePool.connection must commit/rollback open transactions before resetting search_path."""
        src = self._read("api/app/db.py")
        self.assertIn("TransactionStatus.INERROR", src)
        self.assertIn("TransactionStatus.INTRANS", src)
        self.assertIn('conn.execute("SET search_path TO public")', src)

    def test_ready_endpoint_enforces_local_probe_or_auth(self):
        """GET /api/ready must require authentication for non-local requests."""
        src = self._read("api/app/main.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "readiness"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("is_local_probe", fn_src)
        self.assertIn("auth.current_user(request)", fn_src)

    def test_preferences_url_validator_rejects_control_chars_backslashes_and_missing_netloc(self):
        """_validate_optional_http_url must validate raw input before strip and parse via urlsplit."""
        src = self._read("api/app/agendas/preferences.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_validate_optional_http_url")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('"%5c"', fn_src)
        self.assertIn("urllib.parse.urlsplit(clean)", fn_src)
        self.assertIn("not parsed.netloc", fn_src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_public_intake_models_have_length_and_coordinate_bounds(self):
        """NoticeResponseIn, FoiaRequestIn, ContestCitationIn, and PublicWorkOrderIn must cap fields."""
        notices_src = self._read("api/app/notices.py")
        self.assertIn("applicant_name: str = Field(..., max_length=200)", notices_src)
        self.assertIn('cover_note: str = Field(default="", max_length=5000)', notices_src)

        records_src = self._read("api/app/records.py")
        self.assertIn("requester_name: str = Field(..., max_length=200)", records_src)
        self.assertIn('description: str = Field(default="", max_length=5000)', records_src)

        bills_src = self._read("api/app/payments/bills.py")
        self.assertIn("reference_number: str = Field(..., max_length=64)", bills_src)
        self.assertIn('reason: str = Field(default="", max_length=2000)', bills_src)

        comp_src = self._read("api/app/complaints/public.py")
        self.assertIn("description: str = Field(..., max_length=5000)", comp_src)
        self.assertIn("latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)", comp_src)
        self.assertIn("longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)", comp_src)
        self.assertIn("math.isfinite(v)", comp_src)

    def test_staff_search_and_filter_query_params_bounded(self):
        """Audit, PDF remediate, complaints assets/public, and gallery must bound query params."""
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/audit.py"))
        self.assertIn('target_type: str = Query("", max_length=64)', self._read("api/app/audit.py"))
        self.assertIn('module: str = Query("all", max_length=64)', self._read("api/app/pdf_remediate.py"))
        self.assertIn('category: str = Query("", max_length=100)', self._read("api/app/complaints/assets.py"))
        self.assertIn('status: str = Query("", max_length=32)', self._read("api/app/complaints/assets.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/complaints/public.py"))
        self.assertIn('status: str = Query("", max_length=32)', self._read("api/app/complaints/public.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/gallery.py"))

    def test_no_unbounded_async_file_read_in_api(self):
        """Every `await *.read()` in api/app must pass an explicit byte limit."""
        offenders: list[str] = []
        for py_file in sorted((API_DIR / "app").rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Await) and isinstance(node.value, ast.Call):
                    func = node.value.func
                    if (
                        isinstance(func, ast.Attribute)
                        and func.attr == "read"
                        and not node.value.args
                        and not node.value.keywords
                    ):
                        rel = py_file.relative_to(REPO_ROOT)
                        offenders.append(f"{rel}:{node.lineno}")
        self.assertEqual(offenders, [], f"Found unbounded await *.read() calls: {offenders}")

    def test_inline_downloads_use_safe_inline_media_type_2(self):
        """Inline file download handlers must verify magic bytes via safe_inline_media_type."""
        targets = [
            "api/app/records.py",
            "api/app/permits/documents.py",
            "api/app/permits/imports_and_contractors.py",
            "api/app/complaints/enforcement.py",
        ]
        for rel_path in targets:
            src = self._read(rel_path)
            self.assertIn(
                "safe_inline_media_type(",
                src,
                f"{rel_path} must use safe_inline_media_type() for inline responses",
            )

    def test_authenticated_and_sensitive_responses_set_private_no_store(self):
        """Authenticated middleware and sensitive export/PDF routes must send private, no-store."""
        main_src = self._read("api/app/main.py")
        self.assertIn("auth.SESSION_COOKIE", main_src)
        self.assertIn("private, no-store", main_src)

        for rel_path in [
            "api/app/backup/archive.py",
            "api/app/backup/offsite_and_demo.py",
            "api/app/forms.py",
            "api/app/records.py",
            "api/app/utilities.py",
            "api/app/permits/documents.py",
            "api/app/permits/imports_and_contractors.py",
            "api/app/complaints/enforcement.py",
        ]:
            src = self._read(rel_path)
            self.assertIn(
                "private, no-store",
                src,
                f"{rel_path} must set Cache-Control: private, no-store on sensitive downloads",
            )

    def test_error_responses_do_not_leak_raw_exception_strings(self):
        """AI assistant, utility mail batch, and GitHub update check must sanitize errors."""
        ai_src = self._read("api/app/ai_assistant/routes.py")
        self.assertNotIn("str(exc)", ai_src)
        util_src = self._read("api/app/utilities.py")
        self.assertNotIn('f"Print & Mail failed: {exc}"', util_src)
        upd_src = self._read("api/app/updates.py")
        self.assertIn("Unable to reach GitHub API", upd_src)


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

    def test_storage_clients_validate_paths_and_isolate_buckets(self):
        """LocalStorageClient and TenantStorage must validate paths and isolate buckets."""
        src = self._read("api/app/storage.py")
        self.assertIn("def _validate_safe_object_path(", src)

        resolve_src = self._func_src("api/app/storage.py", "_resolve")
        self.assertIn("_validate_safe_object_path(object_name)", resolve_src)
        self.assertIn("bucket_prefix = bucket_root.rstrip(os.sep) + os.sep", resolve_src)

        scope_key_src = self._func_src("api/app/storage.py", "_scope_key")
        self.assertIn("_validate_safe_object_path(object_name)", scope_key_src)

        scope_prefix_src = self._func_src("api/app/storage.py", "_scope_prefix")
        self.assertIn("_validate_safe_object_path(prefix, allow_empty=True)", scope_prefix_src)

    def test_csv_imports_and_profile_update_have_row_caps_and_demo_guards(self):
        """Utility/permit CSV imports must enforce row caps and demo-mode guards; profile update must guard demo mode."""
        util_src = self._func_src("api/app/utilities.py", "import_utility_csv")
        self.assertIn("require_not_demo_mode(", util_src)
        self.assertIn("MAX_UTILITY_CSV_ROWS", util_src)

        reader_src = self._func_src("api/app/permits/imports_and_contractors.py", "_read_csv_dict_rows")
        self.assertIn("MAX_PERMIT_CSV_ROWS", reader_src)
        for fn_name in ("import_parcels_csv", "import_contractors_csv", "import_historical_permits_csv"):
            fn_src = self._func_src("api/app/permits/imports_and_contractors.py", fn_name)
            self.assertIn("require_not_demo_mode(", fn_src, f"{fn_name} missing demo-mode guard")

        prof_src = self._func_src("api/app/my_account.py", "update_my_profile")
        self.assertIn("require_not_demo_mode(", prof_src)


class SourceChecks5Tests(unittest.TestCase):
    def _extract_validator(self):
        src, tree = _parse_file("tenancy.py")

        class _FakeHTTPException(Exception):
            def __init__(self, status_code: int, detail: str = ""):
                super().__init__(detail)
                self.status_code = status_code
                self.detail = detail

        ns: dict = {"re": re, "HTTPException": _FakeHTTPException}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "_CUSTOM_DOMAIN_RE":
                        exec(compile(ast.Module(body=[node], type_ignores=[]), "tenancy.py", "exec"), ns)
            elif isinstance(node, ast.FunctionDef) and node.name == "_validate_custom_domain":
                exec(compile(ast.Module(body=[node], type_ignores=[]), "tenancy.py", "exec"), ns)
        return ns["_validate_custom_domain"], _FakeHTTPException

    def test_create_and_update_tenant_use_validate_custom_domain(self):
        src, tree = _parse_file("tenancy.py")
        for fn_name in ("create_tenant", "update_tenant"):
            fn = _find_func(tree, fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("_validate_custom_domain(", fn_src, f"{fn_name} must validate custom_domain")
            self.assertNotIn("_normalize_host(", fn_src, f"{fn_name} must not use _normalize_host for custom_domain")
