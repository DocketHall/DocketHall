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

"""Regression tests for Round 110 CI workflow hardening and security_guard rules."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import security_guard  # noqa: E402


class Round110WorkflowAndGuardTests(unittest.TestCase):
    def test_release_and_ci_workflows_hardened(self) -> None:
        rel = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertIn("concurrency:", rel)
        self.assertIn("persist-credentials: false", rel)
        self.assertIn("pip install --require-hashes -r api/requirements-dev.txt", rel)
        self.assertIn("verify:\n", rel)
        self.assertIn("needs: verify", rel)
        self.assertNotIn("npm install -g npm@latest", rel)
        self.assertNotIn("npm install -g npm@latest", ci)
        self.assertIn("persist-credentials: false", ci)

    def test_security_guard_frontend_catches_dom_sinks_and_location_calls(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "BadComponent.jsx"
            p.write_text(
                "el.outerHTML = x;\n"
                "el.insertAdjacentHTML('beforeend', x);\n"
                "document.write(x);\n"
                "location.replace(userNext);\n"
                "location.assign(userNext);\n"
                "location.replace('/app');\n"
                "location.assign(safeHttpUrl(userNext));\n",
                encoding="utf-8",
            )
            orig_root = security_guard.ROOT
            try:
                security_guard.ROOT = Path(tmpdir)
                findings = security_guard.check_frontend_file(p)
            finally:
                security_guard.ROOT = orig_root

            self.assertEqual(len(findings), 5, f"Unexpected findings: {findings}")

    def test_security_guard_check26_includes_put(self) -> None:
        src = (ROOT / "scripts" / "security_guard.py").read_text(encoding="utf-8")
        self.assertIn('(".post(", ".patch(", ".put(")', src)


if __name__ == "__main__":
    unittest.main()
