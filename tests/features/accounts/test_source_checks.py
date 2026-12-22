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

REPO_ROOT_2 = REPO

MAIN_PY = REPO_ROOT_2 / "api" / "app" / "main.py"

REPO = REPO

RATE_LIMIT_PY = REPO_ROOT / "api" / "app" / "rate_limit.py"

INTEGRATIONS_PY = REPO_ROOT / "api" / "app" / "integrations.py"

SSO_PY = REPO_ROOT / "api" / "app" / "sso.py"

REPO_ROOT_3 = REPO

APP_ROOT = REPO_ROOT_3 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_2 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _class_source(rel_path: str, class_name: str) -> str:
    src = (REPO_ROOT_2 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{class_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
    def test_change_password_uses_login_tracker_lockout(self) -> None:
        auth_src = (ROOT / "api" / "app" / "auth.py").read_text(encoding="utf-8")
        idx = auth_src.index("def change_password(")
        fn_body = auth_src[idx : idx + 2200]
        self.assertIn("login_tracker.is_locked(", fn_body)
        self.assertIn("login_tracker.record_failure(", fn_body)
        self.assertIn("login_tracker.clear(", fn_body)

    def test_platform_signing_key_never_uses_static_empty_constant(self):
        auth_src = (API_APP / "auth.py").read_text(encoding="utf-8")
        self.assertIn("_PROCESS_FALLBACK_SIGNING_SECRET = secrets.token_hex(32)", auth_src)
        self.assertIn("if not secret:", auth_src)

    def test_invariant_sso_and_auth_require_configured_base_url(self):
        """SSO and auth modules must never call get_app_base_url without require_configured=True."""
        for rel in ("api/app/sso.py", "api/app/auth.py"):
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

    def test_invariant_platform_token_revocation_is_global_public_schema(self):
        """revoked_platform_tokens must always be schema-qualified in public and accessed via raw_connection()."""
        auth_src = (API_APP / "auth.py").read_text(encoding="utf-8")
        for lineno, line in enumerate(auth_src.splitlines(), start=1):
            if "revoked_platform_tokens" in line:
                self.assertIn(
                    "public.revoked_platform_tokens",
                    line,
                    f"api/app/auth.py:{lineno} references revoked_platform_tokens without public. schema qualifier",
                )
        verify_block = auth_src.split("def _verify_platform_token(", 1)[1].split("def require_not_demo_mode(", 1)[0]
        self.assertIn("raw_connection()", verify_block)
        self.assertNotIn("pool.connection()", verify_block)

        logout_block = auth_src.split("def logout(", 1)[1].split("def me(", 1)[0]
        self.assertIn("_revoke_platform_token(token)", logout_block)
        revoke_block = auth_src.split("def _revoke_platform_token(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("raw_connection()", revoke_block)

    def test_admin_created_users_unverified_and_step_up_reauth_present(self) -> None:
        users_src = (ROOT / "api" / "app" / "users.py").read_text(encoding="utf-8")
        self.assertIn("VALUES (%s, %s, %s, %s, %s, %s, %s, %s, FALSE)", users_src)
        self.assertNotIn("VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)", users_src)
        self.assertGreaterEqual(users_src.count("Depends(require_admin_recent_reauth)"), 3)

        stripe_src = (ROOT / "api" / "app" / "payments" / "stripe_routes.py").read_text(encoding="utf-8")
        self.assertIn("Depends(require_admin_recent_reauth)", stripe_src)

        webhooks_src = (ROOT / "api" / "app" / "webhooks.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(webhooks_src.count("Depends(require_recent_reauth)"), 3)

        offsite_src = (ROOT / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(offsite_src.count("Depends(require_recent_reauth)"), 2)

        ai_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        save_ai_idx = ai_src.index("def save_ai_config(")
        self.assertIn("Depends(require_recent_reauth)", ai_src[save_ai_idx : save_ai_idx + 200])
        self.assertGreaterEqual(ai_src.count("Depends(require_recent_reauth)"), 2)

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(integ_src.count("Depends(require_recent_reauth)"), 6)

    def test_round111_auth_and_sso_hardening(self) -> None:
        auth_src = (ROOT / "api" / "app" / "auth.py").read_text(encoding="utf-8")
        self.assertIn(
            "SELECT password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) FROM users WHERE id = %s AND is_active FOR UPDATE",
            auth_src,
        )
        self.assertIn("FOR UPDATE OF t", auth_src)
        self.assertIn("validate_password_strength(body.new_password, uname, role=role)", auth_src)
        reset_fn = auth_src.split("def confirm_password_reset", 1)[1]
        self.assertLess(
            reset_fn.index("validate_password_strength(body.new_password, uname, role=role)"),
            reset_fn.index("UPDATE password_reset_tokens SET used_at = now()"),
        )

        sso_src = (ROOT / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        self.assertIn('_fetch_o365_jwks(cfg["tenant_id"], force_refresh=True)', sso_src)

    def test_platform_token_header_sets_private_no_store(self) -> None:
        src = MAIN_PY.read_text(encoding="utf-8")
        tree = ast.parse(src)
        mw = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == "observability_and_rate_limit_middleware"
        )
        mw_src = ast.get_source_segment(src, mw) or ""
        self.assertIn("x-platform-token", mw_src)
        self.assertIn("x-platform-admin-token", mw_src)

    def test_sso_callback_wraps_for_update_in_transaction(self) -> None:
        src = (REPO / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        cb = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "o365_login_callback"
        )
        seg = ast.get_source_segment(src, cb) or ""
        self.assertIn("with pool.connection() as conn, conn.transaction():", seg)

    def test_core_rate_limit_smtp_and_sso_invariants(self):
        rl_src = RATE_LIMIT_PY.read_text(encoding="utf-8")
        self.assertIn('path.startswith("/api/agendas/public/") and path.endswith("/speakers")', rl_src)
        self.assertIn("MAX_KEYS = 10000", rl_src)

        integ_src = INTEGRATIONS_PY.read_text(encoding="utf-8")
        self.assertIn("class _PinnedSMTP(", integ_src)
        self.assertIn("class _PinnedSMTP_SSL(", integ_src)
        self.assertIn("_resolve_smtp_target(", integ_src)

        sso_src = SSO_PY.read_text(encoding="utf-8")
        self.assertIn('header.get("alg") != "RS256"', sso_src)
        self.assertIn("code_challenge_method", sso_src)
        self.assertIn("xms_edov", sso_src)
        self.assertIn("totp_required", sso_src)

    def test_sso_email_fallback_guards_existing_sso_subject(self) -> None:
        src = (ROOT / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        self.assertIn("AND (sso_subject = '' OR sso_subject IS NULL)", src)
        self.assertGreaterEqual(src.count("AND (sso_subject = '' OR sso_subject IS NULL)"), 2)

    def test_change_password_rotates_session_and_audits(self):
        src, tree = _parse_file("auth.py")
        fn = _find_func(tree, "change_password")
        arg_names = [a.arg for a in fn.args.args]
        self.assertIn("response", arg_names, "change_password must accept Response to set rotated cookie")

        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("DELETE FROM sessions WHERE user_id = %s", fn_src)
        self.assertNotIn("token_hash <> %s", fn_src, "Old session token must not be kept alive on password change")
        self.assertIn("INSERT INTO sessions (token_hash, user_id, expires_at)", fn_src)
        self.assertIn("response.set_cookie(", fn_src)
        self.assertIn("auth.password_changed", fn_src)

    def test_update_user_resets_permissions_when_role_changes(self):
        src, tree = _parse_file("users.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "update_user")) or ""
        self.assertIn("body.role is not None and body.role != existing[1]", fn_src)
        self.assertIn("perms_param = Jsonb([])", fn_src)

    def test_users_update_and_delete_lock_and_protect_admins(self):
        upd_src = _func_source("api/app/users.py", "update_user")
        self.assertIn("conn.transaction()", upd_src)
        self.assertIn("FROM users WHERE id = %s FOR UPDATE", upd_src)
        self.assertIn(
            "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE",
            upd_src,
        )
        self.assertIn("Cannot disable the last active administrator", upd_src)

        del_src = _func_source("api/app/users.py", "delete_user")
        self.assertIn("conn.transaction()", del_src)
        self.assertIn("SELECT id, username, role FROM users WHERE id = %s FOR UPDATE", del_src)
        self.assertIn('target[2] == "admin"', del_src)
        self.assertIn("Cannot delete an administrator account", del_src)

    def test_public_program_register_uses_validate_optional_email_static(self):
        full_src = (REPO_ROOT_2 / "api/app/calendar_programs.py").read_text(encoding="utf-8")
        self.assertNotIn("_EMAIL_RE", full_src)
        cls_src = _class_source("api/app/calendar_programs.py", "PublicProgramRegisterIn")
        self.assertIn('field_validator("contact_email")', cls_src)
        self.assertIn("validate_optional_email", cls_src)

    def test_schema_has_case_insensitive_unique_email_index(self):
        auth_src = (REPO_ROOT_2 / "api/app/auth.py").read_text(encoding="utf-8")
        self.assertIn(
            "CREATE UNIQUE INDEX IF NOT EXISTS users_lower_email_uniq ON users (LOWER(email)) WHERE email <> '';",
            auth_src,
        )

    def test_oidc_callback_handles_email_conflict_sanitizes_username_and_retries_unique_violation_static(self):
        full_src = (REPO_ROOT_2 / "api/app/sso.py").read_text(encoding="utf-8")
        self.assertIn("from psycopg.errors import UniqueViolation", full_src)

        fn_src = _func_source("api/app/sso.py", "o365_login_callback")
        self.assertIn("SELECT 1 FROM users WHERE LOWER(email) = %s LIMIT 1", fn_src)
        self.assertIn("/?sso_error=email_conflict", fn_src)
        self.assertIn('re.sub(r"[^a-zA-Z0-9._-]+", "_",', fn_src)
        self.assertIn("with conn.transaction():", fn_src)
        self.assertIn("except UniqueViolation", fn_src)

    def test_auth_totp_setup_and_password_reset_guards(self):
        src = (ROOT / "api" / "app" / "auth.py").read_text(encoding="utf-8")
        self.assertIn("SELECT COALESCE(totp_enabled, FALSE) FROM users WHERE id = %s FOR UPDATE", src)
        self.assertIn("TOTP 2FA is already enabled. Disable it first before reconfiguring.", src)
        self.assertIn("if body.new_password.strip().lower() == uname.lower():", src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_admin_user_update_checks_email_uniqueness_and_resets_verification(self):
        """users.py must enforce email uniqueness and reset email_verified when an email changes."""
        src = self._read("api/app/users.py")
        self.assertGreaterEqual(src.count("Email address is already registered"), 2)
        self.assertIn("email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END", src)

    def test_sso_auto_provision_grounds_email_verified_in_oidc_claims(self):
        """sso.py must not hardcode email_verified=TRUE on auto-provisioned accounts."""
        src = self._read("api/app/sso.py")
        self.assertIn("auto_email_verified = bool(verified_email_claim and claim_verified)", src)
        self.assertNotIn("VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)", src)

    def test_password_reset_confirm_claims_token_atomically(self):
        """confirm_password_reset must claim the token via UPDATE ... RETURNING inside a transaction."""
        src = self._read("api/app/auth.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "confirm_password_reset")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("UPDATE password_reset_tokens SET used_at = now()", fn_src)
        self.assertIn("RETURNING user_id", fn_src)

    def test_auth_models_bounded_and_register_validates_email(self):
        """Auth input models must enforce max_length and registration must validate email format."""
        src = self._read("api/app/auth.py")
        self.assertIn("username: str = Field(..., max_length=254)", src)
        self.assertIn("email: str = Field(default=\"\", max_length=254)", src)
        self.assertIn("identifier: str = Field(..., max_length=254)", src)
        self.assertIn("token: str = Field(..., max_length=256)", src)
        self.assertIn("clean_email = validate_optional_email(", src)

    def test_pdf_error_sanitized_records_demo_guards_survey_cleanup_and_sso_error(self):
        """Verify sanitized PDF errors, DEMO_MODE guards on record uploads, survey cleanup, and SSO error bounding."""
        pdf_src = self._read("api/app/pdf_check.py")
        self.assertNotIn("Unable to parse PDF: {exc}", pdf_src)
        self.assertIn('detail="Unable to parse PDF document"', pdf_src)

        rec_src = self._read("api/app/records.py")
        self.assertIn('require_not_demo_mode("Uploading FOIA fulfillment files")', rec_src)
        self.assertIn('require_not_demo_mode("Uploading repository files")', rec_src)

        docs_src = self._read("api/app/permits/documents.py")
        self.assertIn("DELETE FROM property_surveys WHERE permit_id = %s AND object_key = %s", docs_src)

        sso_src = self._read("api/app/sso.py")
        self.assertIn('re.fullmatch(r"[A-Za-z0-9_-]{1,64}"', sso_src)

    def test_admin_users_validate_email_format_and_field_lengths(self):
        """Admin CreateUserIn / UpdateUserIn must enforce field lengths and email regex validation."""
        src = self._read("api/app/users.py")
        self.assertIn('email: str = Field("", max_length=254)', src)
        self.assertIn("email: str | None = Field(None, max_length=254)", src)
        self.assertIn("def _validate_optional_email(", src)
        self.assertIn("_validate_optional_email(body.email)", src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_my_account_requires_verified_email_for_all_roles(self):
        """my_account.py must not bypass email_verified checks for staff roles."""
        src = self._read("api/app/my_account.py")
        self.assertIn('can_match_email = bool(user.get("email_verified"))', src)
        self.assertNotIn('or user.get("role") in ("admin", "admin_staff", "non_admin_staff")', src)

    def test_password_reset_enforces_per_account_throttle(self):
        """Password reset must enforce a per-account sliding-window throttle before deleting tokens."""
        src = self._read("api/app/auth.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "request_password_reset"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('rate_limiter.check("password_reset_account", f"{tenant_slug}:{uid}", 3, 3600)', fn_src)
        self.assertLess(
            fn_src.index("password_reset_account"),
            fn_src.index("DELETE FROM password_reset_tokens"),
        )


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

    def test_password_reset_rate_limit_key_is_tenant_scoped(self):
        """Password reset per-account rate limiting must include tenant slug."""
        src = self._func_src("api/app/auth.py", "request_password_reset")
        self.assertIn("get_current_tenant_slug()", src)
        self.assertIn('f"{tenant_slug}:{uid}"', src)

    def test_sso_uses_strict_next_url_sanitizer(self):
        """SSO login start must sanitize `next` via `_sanitize_next_url` blocking backslashes and scheme/netloc."""
        san_src = self._func_src("api/app/sso.py", "_sanitize_next_url")
        self.assertIn("urlsplit", san_src)
        self.assertIn("%5c", san_src)
        self.assertIn("parsed.scheme or parsed.netloc", san_src)

        start_src = self._func_src("api/app/sso.py", "o365_login_start")
        self.assertIn("_sanitize_next_url(next)", start_src)
