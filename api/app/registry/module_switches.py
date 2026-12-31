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


"""Switching a module or its features on and off, for the Modules screen and the assistant alike."""
from fastapi import HTTPException
from pydantic import BaseModel, Field

from .. import registry
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..db import pool
from .module_queries import save_module


class ModuleToggleIn(BaseModel):
    enabled: bool | None = None
    features: dict[str, bool] | None = Field(default=None, max_length=100)


def change_module(module_id: str, body: ModuleToggleIn, admin: dict) -> None:
    """Switch a module, or features in it, on or off."""
    require_not_demo_mode("Toggling modules")
    with pool.connection() as conn:
        mod = next((m for m in registry.modules_of_city(conn) if m.id == module_id), None)
        if not mod:
            raise HTTPException(status_code=404, detail="Module not found")
        features_by_key = {f["key"]: f for f in mod.features}
        applied: dict[str, bool] = {}
        if body.features is not None:
            for k, v in body.features.items():
                if k in features_by_key:
                    if v and not registry.is_feature_available(features_by_key[k]):
                        raise HTTPException(
                            status_code=403,
                            detail="This experimental feature is disabled on this server",
                        )
                    applied[k] = bool(v)

        new_enabled = save_module(conn, module_id, body.enabled, applied)
        if body.enabled is not None:
            record_audit(
                admin["username"],
                "module.enabled" if new_enabled else "module.disabled",
                "modules",
                module_id,
                f"{'Enabled' if new_enabled else 'Disabled'} module '{module_id}'", conn=conn,
            )
        if applied:
            record_audit(
                admin["username"],
                "module.features_updated",
                "modules",
                module_id,
                f"Updated features for '{module_id}': {applied}", conn=conn,
            )
