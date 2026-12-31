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

import type { BrandingOut, SystemUpdateInfoOut } from '../../core/apiTypes/index.js';

/** The general settings the preferences page edits, by their API names (api/app/branding_models.py). */

export type ThemeKey =
  | 'theme_primary' | 'theme_secondary' | 'theme_tint' | 'theme_bg'
  | 'theme_surface' | 'theme_header_bg' | 'theme_footer_bg';

export type TextKey =
  | 'city_title' | 'city_timezone' | 'alert_title' | 'alert_message' | 'alert_link_url' | 'alert_link_label'
  | 'footer_text' | 'footer_important_numbers' | 'office_address' | 'office_phone' | 'records_law_name'
  | 'city_website_url' | 'city_website_label' | 'directory_url' | 'directory_label' | 'home_heading' | 'home_intro_body';

export type ThemeColors = Record<ThemeKey, string>;

export interface BrandingForm extends Record<TextKey | ThemeKey, string> {
  alert_enabled: boolean;
  alert_level: string;
  home_hidden_cards: string[];
}

/** `GET /api/branding`. */
export type BrandingAnswer = BrandingOut;

/** The part of the settings that fills the form. */
export type BrandingSettings = Partial<BrandingForm>;

export type SetField = <K extends keyof BrandingForm>(key: K, value: BrandingForm[K]) => void;

/** Takes the fields that were changed. */
export type SetForm = (fields: Partial<BrandingForm>) => void;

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

/** `/api/system/updates` (api/app/updates.py). */
export type SystemUpdateInfo = SystemUpdateInfoOut;
