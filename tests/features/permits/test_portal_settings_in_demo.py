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

"""The permit portal settings cannot be changed on a demo site."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi import HTTPException


class DemoPortalSettingsTests(unittest.TestCase):
    def test_update_portal_settings_blocked_in_demo_mode(self):
        from app.modules.permits.catalog_routes import PortalSettingsIn, update_portal_settings

        with patch("app.modules.permits.catalog_routes.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as ctx:
                update_portal_settings(PortalSettingsIn(), {"username": "admin", "role": "admin"})
            self.assertEqual(ctx.exception.status_code, 403)
