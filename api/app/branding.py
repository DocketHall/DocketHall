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

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import BaseModel, Field

from .auth.config import require_not_demo_mode
from .auth.sessions import require_permission
from .branding_models import BrandingOut
from .site_settings import general, images
from .site_settings.models import GeneralPreferencesIn
from .storage import kinds_for_the_browser
from .answers import LEFT_OUT, Answer
from .site_settings.values import HomeBlogPosition, HomeBlogStyle

router = APIRouter(prefix="/api/branding", tags=["branding"])


class SavedBrandingOut(Answer):
    city_title: str
    alert_enabled: bool
    alert_level: str
    alert_title: str
    alert_message: str
    alert_link_url: str
    alert_link_label: str
    office_address: str
    office_phone: str
    records_law_name: str
    footer_text: str
    footer_important_numbers: str
    city_website_url: str
    city_website_label: str
    theme_primary: str
    theme_secondary: str
    theme_tint: str
    theme_bg: str
    theme_surface: str
    theme_header_bg: str
    theme_footer_bg: str
    directory_url: str
    directory_label: str
    home_heading: str
    home_intro_body: str
    home_blog_enabled: bool
    home_blog_count: int
    home_blog_style: HomeBlogStyle
    home_blog_position: HomeBlogPosition
    home_blog_heading: str
    home_hidden_cards: list[str]
    city_logo_key: str = LEFT_OUT
    has_city_logo: bool
    hero_image_key: str = LEFT_OUT
    has_hero_image: bool
    logo_version: str
    hero_version: str
    city_timezone: str = LEFT_OUT
    city_timezone_effective: str = LEFT_OUT
    demo_mode: bool = LEFT_OUT
    managed_hosting: bool = LEFT_OUT


@router.get("", response_model=BrandingOut, response_model_exclude_unset=True)
def get_branding():
    return {**general.get_preferences_branding(), "upload_kinds": kinds_for_the_browser()}


class HomeTextIn(BaseModel):
    home_heading: str | None = Field(default=None, max_length=500)
    home_intro_body: str | None = Field(default=None, max_length=200000)
    home_blog_enabled: bool | None = None
    home_blog_count: int | None = None
    home_blog_style: Literal["cards", "full"] | None = None
    home_blog_position: Literal["above_services", "below_services"] | None = None
    home_blog_heading: str | None = Field(default=None, max_length=500)


@router.put("", response_model=SavedBrandingOut, response_model_exclude_unset=True)
def update_branding(
    body: GeneralPreferencesIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    # audit-exempt: delegates to general.update_general_preferences which calls record_audit()
    return general.update_general_preferences(body, user)


@router.put("/home-text", response_model=SavedBrandingOut, response_model_exclude_unset=True)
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


@router.get("/logo", response_class=Response)
def get_branding_logo():
    return images.get_preferences_logo()


@router.post("/logo", response_model=SavedBrandingOut, response_model_exclude_unset=True)
async def upload_branding_logo(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("settings.manage")),
):
    # audit-exempt: site_settings/images.py records it with the change
    return await images.upload_preferences_logo(file=file, _=user)


@router.delete("/logo", response_model=SavedBrandingOut, response_model_exclude_unset=True)
def delete_branding_logo(
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Deleting branding logo")
    # audit-exempt: site_settings/images.py records it with the change
    return images.delete_preferences_logo(user)


@router.get("/hero", response_class=Response)
def get_branding_hero():
    return images.get_preferences_hero()


@router.post("/hero", response_model=SavedBrandingOut, response_model_exclude_unset=True)
async def upload_branding_hero(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("settings.manage")),
):
    # audit-exempt: site_settings/images.py records it with the change
    return await images.upload_preferences_hero(file=file, _=user)


@router.delete("/hero", response_model=SavedBrandingOut, response_model_exclude_unset=True)
def delete_branding_hero(
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Deleting branding hero image")
    # audit-exempt: site_settings/images.py records it with the change
    return images.delete_preferences_hero(user)
