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

"""Core site branding & general preferences endpoints."""
from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth.config import require_not_demo_mode
from .auth.sessions import require_permission
from .branding_models import BrandingOut
from .site_settings import general, images
from .site_settings.models import GeneralPreferencesIn

router = APIRouter(prefix="/api/branding", tags=["branding"])


@router.get("", response_model=BrandingOut, response_model_exclude_unset=True)
def get_branding():
    return general.get_preferences_branding()


class HomeTextIn(BaseModel):
    home_heading: str | None = Field(default=None, max_length=500)
    home_intro_body: str | None = Field(default=None, max_length=200000)
    home_blog_enabled: bool | None = None
    home_blog_count: int | None = None
    home_blog_style: Literal["cards", "full"] | None = None
    home_blog_position: Literal["above_services", "below_services"] | None = None
    home_blog_heading: str | None = Field(default=None, max_length=500)


@router.put("")
def update_branding(
    body: GeneralPreferencesIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    # audit-exempt: delegates to general.update_general_preferences which calls record_audit()
    return general.update_general_preferences(body, user)


@router.put("/home-text")
def update_branding_home_text(
    body: HomeTextIn,
    user: dict = Depends(require_permission("settings.manage", "pages.manage", "blog.manage")),
):
    # audit-exempt: delegates to general.update_home_text which calls record_audit()
    return general.update_home_text(
        body.home_heading,
        body.home_intro_body,
        home_blog_enabled=body.home_blog_enabled,
        home_blog_count=body.home_blog_count,
        home_blog_style=body.home_blog_style,
        home_blog_position=body.home_blog_position,
        home_blog_heading=body.home_blog_heading,
        actor=user["username"],
    )


@router.get("/logo")
def get_branding_logo():
    return images.get_preferences_logo()


@router.post("/logo")
async def upload_branding_logo(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("settings.manage")),
):
    res = await images.upload_preferences_logo(file=file, _=user)
    record_audit(user["username"], "branding.logo_uploaded", "agenda_preferences", 1, "Uploaded site branding logo")
    return res


@router.delete("/logo")
def delete_branding_logo(
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Deleting branding logo")
    res = images.delete_preferences_logo(user)
    record_audit(user["username"], "branding.logo_deleted", "agenda_preferences", 1, "Deleted site branding logo")
    return res


@router.get("/hero")
def get_branding_hero():
    return images.get_preferences_hero()


@router.post("/hero")
async def upload_branding_hero(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("settings.manage")),
):
    res = await images.upload_preferences_hero(file=file, _=user)
    record_audit(user["username"], "branding.hero_uploaded", "agenda_preferences", 1, "Uploaded site branding hero image")
    return res


@router.delete("/hero")
def delete_branding_hero(
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Deleting branding hero image")
    res = images.delete_preferences_hero(user)
    record_audit(user["username"], "branding.hero_deleted", "agenda_preferences", 1, "Deleted site branding hero image")
    return res
