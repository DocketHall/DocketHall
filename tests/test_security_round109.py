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

"""Regression tests for Round 109 cloud-init, health-check, and demo-reset hardening."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent


class Round109OpsScriptsTests(unittest.TestCase):
    def test_scripts_pass_bash_syntax(self) -> None:
        for rel in ("scripts/health-check.sh", "scripts/demo-reset.sh"):
            proc = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"{rel} syntax error: {proc.stderr}")

    def test_cloud_init_runs_bash_euo_pipefail_with_trap_and_chained_sha256(self) -> None:
        cloud_init = (ROOT / "scripts" / "cloud-init.yaml").read_text(encoding="utf-8")
        self.assertIn("- bash", cloud_init)
        self.assertIn("- -euo", cloud_init)
        self.assertIn("- pipefail", cloud_init)
        self.assertIn("trap 'rm -f \"${TMP_INSTALL:-}\"' EXIT", cloud_init)
        self.assertIn('sha256sum -c - && bash "$TMP_INSTALL"', cloud_init)

    def test_health_check_uses_exact_stack_namespace_and_service_name(self) -> None:
        health = (ROOT / "scripts" / "health-check.sh").read_text(encoding="utf-8")
        self.assertIn("label=com.docker.stack.namespace=${STACK_NAME}", health)
        self.assertIn("'$1==s {print $2; exit}'", health)
        self.assertNotIn('--filter "name=${STACK_NAME}_${svc}"', health)

    def test_demo_reset_deletes_dotfiles_with_find(self) -> None:
        demo_reset = (ROOT / "scripts" / "demo-reset.sh").read_text(encoding="utf-8")
        self.assertIn("find /data/records -mindepth 1 -delete", demo_reset)
        self.assertNotIn("rm -rf /data/records/*", demo_reset)


if __name__ == "__main__":
    unittest.main()
