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

"""The addresses for modules: which are on, the menus they add, and the Modules screen."""
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import registry
from .audit import record_audit
from .auth.sessions import current_user, require_admin
from .auth.roles import has_permission
from .auth.config import require_not_demo_mode
from .db import pool
from .module_queries import save_module, save_preset
from .registry_models import ModulesOut, PublicModulesOut

router = APIRouter(prefix="/api", tags=["modules"])


class ModuleToggleIn(BaseModel):
    enabled: bool | None = None
    features: dict[str, bool] | None = Field(default=None, max_length=100)


class PresetApplyIn(BaseModel):
    preset: str = Field(..., max_length=1000)


@router.get("/modules/public", response_model=PublicModulesOut, response_model_exclude_unset=True)
def list_public_modules():
    """Return IDs of currently enabled modules and their enabled sub-features for the public portal."""
    enabled_ids = registry.get_enabled_module_ids()
    all_feats = registry.get_all_module_features()
    registered = {m.id: m for m in registry.get_all_registered_modules()}
    return {
        "enabled": enabled_ids,
        "features": {mid: all_feats.get(mid, {}) for mid in enabled_ids},
        "pages": [
            {"id": mid, **asdict(page)} for mid in enabled_ids if (page := registered[mid].public.page) is not None
        ],
    }


@router.get("/modules", response_model=ModulesOut, response_model_exclude_unset=True)
def list_modules(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    all_feats = registry.get_all_module_features()
    modules_out = []
    for mod in registry.get_enabled_modules():
        mod_feats = all_feats.get(mod.id, {})
        visible_groups = []
        for grp in mod.nav_groups:
            req_perm = grp.get("permission")
            if req_perm and not has_permission(user, req_perm):
                continue
            visible_items = []
            for it in grp.get("items", []):
                if it.get("permission") and not has_permission(user, it["permission"]):
                    continue
                feat_key = it.get("feature")
                if feat_key and not mod_feats.get(feat_key, True):
                    continue
                visible_items.append(it)
            if visible_items:
                visible_groups.append({
                    "id": grp["id"],
                    "label": grp["label"],
                    "section_title": grp.get("section_title", mod.name),
                    "items": visible_items,
                })
        modules_out.append({
            "id": mod.id,
            "name": mod.name,
            "description": mod.description,
            "enabled_features": mod_feats,
            "nav_groups": visible_groups,
        })

    return {
        "modules": modules_out,
        "permissions_catalog": registry.all_permissions_catalog(),
    }


@router.get("/modules/admin")
def list_modules_admin(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        modules = registry.modules_of_city(conn)
    enabled_ids = set(registry.get_enabled_module_ids())
    all_feats = registry.get_all_module_features()
    return [
        {
            "id": mod.id,
            "name": mod.name,
            "description": mod.description,
            "enabled": mod.id in enabled_ids,
            "permissions": mod.permissions,
            "features": [
                {
                    "key": f["key"],
                    "label": f["label"],
                    "description": f.get("description", ""),
                    "default": bool(f.get("default", True)),
                    "enabled": all_feats.get(mod.id, {}).get(f["key"], bool(f.get("default", True))),
                }
                for f in mod.features
                if registry.is_feature_available(f)
            ],
        }
        for mod in modules
    ]


@router.get("/modules/admin/presets")
def list_module_presets(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        modules = registry.modules_of_city(conn)
    return [
        {
            "id": pid,
            "label": p["label"],
            "description": p["description"],
            "enabled_modules": [m.id for m in modules if pid == "full" or pid in m.presets],
        }
        for pid, p in registry.MODULE_PRESETS.items()
    ]


@router.post("/modules/admin/preset")
def apply_module_preset(body: PresetApplyIn, admin: dict = Depends(require_admin)):
    require_not_demo_mode("Applying module presets")
    if body.preset not in registry.MODULE_PRESETS:
        raise HTTPException(status_code=400, detail="Unknown preset")
    with pool.connection() as conn:
        for mod in registry.modules_of_city(conn):
            mid = mod.id
            # The presets are about the modules every city has.
            if mod.city_only and body.preset != "full":
                continue
            is_on = body.preset == "full" or body.preset in mod.presets
            if body.preset == "full":
                feats_map = {f["key"]: registry.is_feature_available(f) for f in mod.features}
            else:
                ov = mod.presets.get(body.preset, {})
                feats_map = {f["key"]: bool(ov.get(f["key"], f.get("default", True))) for f in mod.features}
            save_preset(conn, mid, is_on, feats_map)
    record_audit(admin["username"], "module.preset_applied", "modules", body.preset, f"Applied module preset '{body.preset}'")
    return list_modules_admin()


@router.patch("/modules/admin/{module_id}")
def toggle_module_admin(
    module_id: str,
    body: ModuleToggleIn,
    admin: dict = Depends(require_admin),
):
    # audit-exempt: change_module calls record_audit()
    change_module(module_id, body, admin)
    return list_modules_admin()


def change_module(module_id: str, body: ModuleToggleIn, admin: dict) -> None:
    """Switch a module, or features in it, on or off, for the screen and the assistant alike."""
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
            f"{'Enabled' if new_enabled else 'Disabled'} module '{module_id}'",
        )
    if applied:
        record_audit(
            admin["username"],
            "module.features_updated",
            "modules",
            module_id,
            f"Updated features for '{module_id}': {applied}",
        )
