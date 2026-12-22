"""Regression tests for Round 62 security hardening fixes."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


class SecurityRound62Tests(unittest.TestCase):
    def test_updates_repo_validation_and_nofollow_status_read(self):
        from app import updates

        for bad_repo in ("", "noslash", "a/b/c", "a/..", "../b", "a/b?x=1", "a/b#frag"):
            commits, err = updates._fetch_github_commits(bad_repo)
            self.assertEqual(commits, [])
            self.assertEqual(err, "Invalid GitHub repository configured")

        with tempfile.TemporaryDirectory() as tmpdir:
            secret_file = Path(tmpdir) / "secret.json"
            secret_file.write_text(json.dumps({"state": "leaked"}), encoding="utf-8")
            upgrade_dir = Path(tmpdir) / "upgrade"
            upgrade_dir.mkdir()
            (upgrade_dir / ".host-watcher-enabled").touch()
            (upgrade_dir / "upgrade.log").write_text("should not be read", encoding="utf-8")
            os.symlink(secret_file, upgrade_dir / "status.json")

            with patch.object(updates, "UPGRADE_DIR", str(upgrade_dir)):
                supported, status_data, log_tail = updates._read_upgrade_state()
                self.assertTrue(supported)
                self.assertEqual(status_data, {"state": "idle"})
                self.assertEqual(log_tail, "")

    def test_utilities_webhook_multi_tenant_secret_and_terminal_status_guard(self):
        src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("if is_multi_tenant():", src)
        self.assertIn("COALESCE(mail_status, '') NOT IN ('delivered', 'returned')", src)

    def test_workflows_avoid_shell_interpolation_and_pin_trivy_and_sast(self):
        release_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertNotIn("${{ github.ref }}", release_yml)
        self.assertNotIn("${{ github.repository_owner }}", release_yml)
        self.assertIn("$GITHUB_REPOSITORY_OWNER", release_yml)
        self.assertIn("$GITHUB_REF", release_yml)
        self.assertIn("python scripts/security_guard.py", release_yml)
        self.assertIn("pip-audit -r api/requirements.txt", release_yml)
        self.assertIn("npm audit --audit-level=high", release_yml)

        pinned_trivy = "aquasec/trivy:0.58.2@sha256:"
        self.assertIn(pinned_trivy, release_yml)
        self.assertIn(pinned_trivy, ci_yml)

    def test_provisioning_and_demo_scripts_hardened(self):
        cloud_init = (ROOT / "scripts" / "cloud-init.yaml").read_text(encoding="utf-8")
        self.assertIn("^[0-9a-f]{40}$", cloud_init)
        self.assertIn('if [ -z "${INSTALL_SHA256:-}" ]; then', cloud_init)
        self.assertIn("--proto '=https' --tlsv1.2", cloud_init)

        for rel in ("scripts/demo-reset.sh", "scripts/upgrade-demo.sh"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("verified_release_ref main HEAD", src, f"{rel} must verify git signatures")

        install_vps = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("^/[A-Za-z0-9._/-]+$", install_vps)
        self.assertIn('"$CIVICDESK_PORT" -lt 1024', install_vps)
        self.assertIn("--proto '=https' --tlsv1.2", install_vps)
        self.assertIn('CIVICDESK_PULL_ONLY:-true', install_vps)
        self.assertNotIn(":${CIVICDESK_PORT}", install_vps.splitlines()[-2])
