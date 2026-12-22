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

"""Regression tests for Round 107 upgrade, deploy, and backup script hardening."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent


class Round107ScriptsHardeningTests(unittest.TestCase):
    def test_scripts_pass_bash_syntax(self) -> None:
        for rel in ("scripts/upgrade.sh", "scripts/install-vps.sh", "scripts/deploy.sh", "scripts/backup-offsite.sh"):
            proc = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"{rel} syntax error: {proc.stderr}")

    def test_upgrade_and_deploy_pin_commit_sha_and_support_cosign(self) -> None:
        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        install = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")

        self.assertIn('CIVICDESK_UPGRADE_COMMIT="$FULL_COMMIT"', upgrade)
        self.assertIn('normalize_sha_tag "$CIVICDESK_UPGRADE_COMMIT"', deploy)
        self.assertIn('echo "sha-${raw}"', deploy)
        self.assertIn("CIVICDESK_VERIFY_IMAGE_SIG", deploy)
        self.assertIn("verify_image ", deploy)
        self.assertNotIn('CIVICDESK_TAG "${CIVICDESK_TAG:-latest}"', install)

    def test_deploy_removes_unpinned_node20_root_fallback(self) -> None:
        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertNotIn("node:20-alpine", deploy)

    def test_backup_offsite_uses_swarm_service_labels_and_removes_plaintext_after_gpg(self) -> None:
        backup = (ROOT / "scripts" / "backup-offsite.sh").read_text(encoding="utf-8")
        self.assertIn('label=com.docker.swarm.service.name=${STACK_NAME}_db', backup)
        self.assertIn('label=com.docker.swarm.service.name=${STACK_NAME}_api', backup)
        self.assertIn('label=com.docker.swarm.service.name=${STACK_NAME}_seaweedfs', backup)
        self.assertNotIn('--filter "name=${STACK_NAME}_db"', backup)
        self.assertIn('test -s "${DEST}/backup.tar.gpg"', backup)
        self.assertIn('rm -f "${DEST}/postgres.dump" "${DEST}/storage_data.tar.gz" "${DEST}/SHA256SUMS"', backup)


if __name__ == "__main__":
    unittest.main()
