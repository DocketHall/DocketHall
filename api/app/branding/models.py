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

"""What the public branding endpoint answers, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ..answers import PublicAnswer
from ..site_settings.values import HomeBlogPosition, HomeBlogStyle


class SmallerFilesOut(PublicAnswer):
    """Files of a kind that have a lower limit than its others."""
    accept: str
    max_bytes: int
    too_large: str


class UploadKindOut(PublicAnswer):
    accept: str
    types: str
    size: str
    max_bytes: int
    too_large: str
    wrong_type: str
    not_offered: str
    smaller: SmallerFilesOut | None


class BrandingOut(PublicAnswer):
    city_title: str
    city_timezone: str
    city_timezone_effective: str
    has_city_logo: bool
    logo_version: str
    has_hero_image: bool
    hero_version: str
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
    demo_mode: bool
    managed_hosting: bool
    theme_primary: str
    theme_secondary: str
    theme_tint: str
    theme_bg: str
    theme_surface: str
    theme_header_bg: str
    theme_footer_bg: str
    upload_kinds: dict[str, UploadKindOut]
