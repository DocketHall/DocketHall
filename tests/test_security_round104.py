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

"""Regression tests for Round 104 security hardening."""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "api"))

from app.csv_utils import csv_safe  # noqa: E402

try:
    from fastapi import HTTPException
    from app import registry as registry_mod

    HAS_REGISTRY_DEPS = True
except ImportError:
    HAS_REGISTRY_DEPS = False


class CsvSafeWhitespaceTest(unittest.TestCase):
    def test_csv_safe_neutralizes_unicode_and_vertical_whitespace(self):
        self.assertEqual(csv_safe("\x0b=1+1"), "'\x0b=1+1")
        self.assertEqual(csv_safe("\x0c+SUM(A1)"), "'\x0c+SUM(A1)")
        self.assertEqual(csv_safe("\u00a0@CMD"), "'\u00a0@CMD")
        self.assertEqual(csv_safe(" =1+1"), "' =1+1")
        self.assertEqual(csv_safe("-123.45"), "-123.45")
        self.assertEqual(csv_safe("Normal Text"), "Normal Text")


@unittest.skipUnless(HAS_REGISTRY_DEPS, "API dependencies not installed")
class RegistryFailClosedAndAuditTest(unittest.TestCase):
    def test_registry_gates_fail_closed_with_503_on_db_error(self):
        with patch.object(registry_mod.pool, "connection", side_effect=RuntimeError("db down")):
            for fn in (
                registry_mod.get_enabled_module_ids,
                registry_mod.get_hidden_home_cards,
                registry_mod.get_all_module_features,
            ):
                with self.assertRaises(HTTPException) as ctx:
                    fn()
                self.assertEqual(ctx.exception.status_code, 503)

    def test_toggle_module_admin_audits_only_valid_applied_keys(self):
        fake_conn = MagicMock()
        fake_conn.execute.return_value.fetchone.return_value = (True, {})
        fake_cm = MagicMock()
        fake_cm.__enter__.return_value = fake_conn
        fake_cm.__exit__.return_value = False

        # Pick a registered module that has at least one feature key
        target_mid = None
        valid_key = None
        for mid, mod in registry_mod._REGISTERED.items():
            if mod.features:
                target_mid = mid
                valid_key = mod.features[0]["key"]
                break
        self.assertIsNotNone(target_mid)

        with (
            patch.object(registry_mod, "require_not_demo_mode"),
            patch.object(registry_mod.pool, "connection", return_value=fake_cm),
            patch.object(registry_mod, "list_modules_admin", return_value=[]),
            patch.object(registry_mod, "record_audit") as mock_audit,
        ):
            # Only unknown keys -> no features_updated audit
            registry_mod.toggle_module_admin(
                target_mid,
                registry_mod.ModuleToggleIn(features={"__bogus_key__": True}),
                {"username": "admin"},
            )
            mock_audit.assert_not_called()

            # Mixed valid and unknown keys -> only valid key appears in audit summary
            registry_mod.toggle_module_admin(
                target_mid,
                registry_mod.ModuleToggleIn(features={valid_key: False, "__bogus_key__": True}),
                {"username": "admin"},
            )
            mock_audit.assert_called_once()
            summary = mock_audit.call_args[0][4]
            self.assertIn(valid_key, summary)
            self.assertNotIn("__bogus_key__", summary)


if __name__ == "__main__":
    unittest.main()
