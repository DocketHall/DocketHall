from __future__ import annotations

from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


class TestSecurityRound116(unittest.TestCase):
    def test_docker_stack_wires_secrets_encryption_key(self):
        src = _read("docker-stack.yml")
        self.assertIn("SECRETS_ENCRYPTION_KEY_FILE:", src)
        self.assertIn("/run/secrets/secrets_encryption_key", src)
        self.assertIn("- secrets_encryption_key", src)
        self.assertIn("name: ${CIVICDESK_SECRET_PREFIX:-}secrets_encryption_key", src)

    def test_nginx_rate_limits_cover_public_payment_checkout_and_verify(self):
        src = _read("web/nginx_rate_limits.conf")
        self.assertIn("payments/checkout", src)
        self.assertIn("payments/verify-session", src)

    def test_auth_modal_scrubs_reset_token_from_url_on_mount(self):
        src = _read("web/src/public/AuthModal.jsx")
        # Ensure URLSearchParams deletion of 'reset' happens inside the initialResetToken effect
        self.assertIn("sp.delete('reset')", src)
        self.assertIn("history.replaceState", src)

    def test_theme_validates_hex_colors_before_set_property(self):
        src = _read("web/src/core/theme.js")
        self.assertIn("export function sanitizeHexColor", src)
        self.assertIn("sanitizeHexColor(theme.theme_primary", src)
        self.assertIn("sanitizeHexColor(theme.theme_secondary", src)
        self.assertIn("sanitizeHexColor(theme.theme_header_bg", src)

    def test_utility_workspace_and_backup_page_use_api_and_safe_urls(self):
        util_src = _read("web/src/modules/utilities/UtilityBillingWorkspace.jsx")
        self.assertIn("safeHttpUrl(batchResult.pdf_url)", util_src)
        self.assertIn("safeHttpUrl(b.pdf_url)", util_src)
        self.assertIn("api('/api/utilities/import-csv'", util_src)

        bk_src = _read("web/src/core/BackupRestorePage.jsx")
        self.assertIn("safeHttpUrl(chk.route)", bk_src)
        self.assertIn("api('/api/backup/import'", bk_src)

    def test_deployment_scripts_hardening(self):
        snap_src = _read("scripts/demo-snapshot.sh")
        self.assertIn("umask 077", snap_src)
        self.assertIn('chmod 700 "$SNAP_DIR"', snap_src)

        vps_src = _read("scripts/install-vps.sh")
        self.assertIn('chmod 700 "$UPGRADE_DIR"', vps_src)
        self.assertNotIn('chmod 755 "$UPGRADE_DIR"', vps_src)

        deploy_src = _read("scripts/deploy.sh")
        self.assertIn("^[a-z0-9][a-z0-9-]{0,31}$", deploy_src)

        teardown_src = _read("scripts/teardown.sh")
        self.assertIn('docker secret rm "${CIVICDESK_SECRET_PREFIX}${sec}"', teardown_src)
        self.assertIn("postgres_password", teardown_src)
        self.assertNotIn("docker secret rm postgres_password", teardown_src)


if __name__ == "__main__":
    unittest.main()
