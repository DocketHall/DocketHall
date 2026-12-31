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

"""Modules."""

from __future__ import annotations

import pytest

import unittest
from unittest.mock import MagicMock, patch

from app import registry as registry_mod
from app.registry import module_switches, routes as registry_routes
from fastapi import HTTPException


class ModulesTests(unittest.TestCase):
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

    @pytest.mark.usefixtures("api_app")  # loads the modules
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
            patch.object(module_switches, "require_not_demo_mode"),
            patch.object(module_switches.pool, "connection", return_value=fake_cm),
            patch.object(registry_routes, "list_modules_admin", return_value=[]),
            patch.object(module_switches, "record_audit") as mock_audit,
        ):
            # Only unknown keys -> no features_updated audit
            registry_routes.toggle_module_admin(
                target_mid,
                registry_routes.ModuleToggleIn(features={"__bogus_key__": True}),
                {"username": "admin"},
            )
            mock_audit.assert_not_called()

            # Mixed valid and unknown keys -> only valid key appears in audit summary
            registry_routes.toggle_module_admin(
                target_mid,
                registry_routes.ModuleToggleIn(features={valid_key: False, "__bogus_key__": True}),
                {"username": "admin"},
            )
            mock_audit.assert_called_once()
            summary = mock_audit.call_args[0][4]
            self.assertIn(valid_key, summary)
            self.assertNotIn("__bogus_key__", summary)
