/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/** The general settings the preferences page edits, by their API names (api/app/branding_models.py). */

export type ThemeKey =
  | 'theme_primary' | 'theme_secondary' | 'theme_tint' | 'theme_bg'
  | 'theme_surface' | 'theme_header_bg' | 'theme_footer_bg';

export type TextKey =
  | 'city_title' | 'city_timezone' | 'alert_title' | 'alert_message' | 'alert_link_url' | 'alert_link_label'
  | 'footer_text' | 'footer_important_numbers' | 'office_address' | 'office_phone'
  | 'city_website_url' | 'city_website_label' | 'directory_url' | 'directory_label' | 'home_heading' | 'home_intro_body';

export type ThemeColors = Record<ThemeKey, string>;

export interface BrandingForm extends Record<TextKey | ThemeKey, string> {
  alert_enabled: boolean;
  alert_level: string;
  home_hidden_cards: string[];
}

/** The saved general settings (api/app/site_settings/queries.py, `load_site_settings`). */
export interface SiteSettings extends Record<Exclude<TextKey, 'city_timezone'> | ThemeKey, string> {
  alert_enabled: boolean;
  alert_level: string;
  home_hidden_cards: string[];
  home_blog_enabled: boolean;
  home_blog_count: number;
  home_blog_style: 'cards' | 'full';
  home_blog_position: 'above_services' | 'below_services';
  home_blog_heading: string;
  has_city_logo: boolean;
  has_hero_image: boolean;
}

/** Where the images are stored. Sent after a change, but not by `GET /api/branding`. */
export interface StoredSiteSettings extends SiteSettings {
  city_logo_key: string;
  hero_image_key: string;
}

interface TimeZoneSettings {
  /** "" when none is chosen. */
  city_timezone: string;
  /** What dates use now, including the default. */
  city_timezone_effective: string;
}

/** `GET /api/branding`. */
export interface BrandingAnswer extends SiteSettings, TimeZoneSettings {
  demo_mode: boolean;
  managed_hosting: boolean;
}

/** `PUT /api/branding`. */
export interface SavedBranding extends StoredSiteSettings, TimeZoneSettings {}

/** The part of the settings that fills the form. */
export type BrandingSettings = Partial<BrandingForm>;

export type SetField = <K extends keyof BrandingForm>(key: K, value: BrandingForm[K]) => void;

export type SetForm = (update: (prev: BrandingForm) => BrandingForm) => void;

export interface StatusLine {
  text: string;
  isError: boolean;
}

/** What `onBrandingChange` is told, so the shell's header can follow. */
export interface BrandingChange {
  cityTitle: string | undefined;
  hasLogo: boolean;
  logoVer: number;
}

export interface RecentCommit {
  sha: string;
  full_sha: string;
  message: string;
  date: string;
  url: string;
}

/** `/api/system/updates` (api/app/updates.py). */
export interface SystemUpdateInfo {
  repo: string;
  current_commit: string;
  latest_commit: string;
  latest_message: string;
  latest_date: string;
  update_available: boolean;
  recent_commits: RecentCommit[];
  github_error: string;
  upgrade_supported: boolean;
  /** What the host's updater last wrote, or `idle`. */
  upgrade_status: { state?: string; message?: string; requested_by?: string; requested_at?: string; interrupted?: boolean };
  upgrade_log: string;
}
