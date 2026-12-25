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

import { DEFAULT_THEME } from '../../core/theme.js';
import { changedFields } from '../../core/formFields.js';
import type { BrandingForm, BrandingSettings, TextKey, ThemeColors, ThemeKey } from './types.js';

export const COLOR_FIELDS: { key: ThemeKey; label: string }[] = [
  { key: 'theme_primary', label: 'Primary Accent (buttons, links, active tabs)' },
  { key: 'theme_secondary', label: 'Secondary Accent (borders, focus rings)' },
  { key: 'theme_tint', label: 'Soft Highlight (active sidebar item)' },
  { key: 'theme_bg', label: 'Page Background' },
  { key: 'theme_surface', label: 'Card & Sidebar Surface' },
  { key: 'theme_header_bg', label: 'Header Background' },
  { key: 'theme_footer_bg', label: 'Footer Background (blank matches the primary accent)' },
];

const THEME_KEYS = COLOR_FIELDS.map((f) => f.key);
const TEXT_KEYS: TextKey[] = [
  'city_title', 'city_timezone', 'alert_title', 'alert_message', 'alert_link_url', 'alert_link_label', 'footer_text', 'footer_important_numbers',
  'office_address', 'office_phone',
  'city_website_url', 'city_website_label', 'directory_url', 'directory_label', 'home_heading', 'home_intro_body',
];

// fromEntries loses the key names, here and below; the casts give them back.
export const themeOf = (form: Partial<ThemeColors>) =>
  Object.fromEntries(THEME_KEYS.map((k) => [k, form[k] || DEFAULT_THEME[k]])) as ThemeColors;

/** The saved fields, by their API names. */
export function formFromBranding(b: BrandingSettings | null): BrandingForm {
  return {
    ...(Object.fromEntries(TEXT_KEYS.map((k) => [k, b?.[k] || ''])) as Record<TextKey, string>),
    alert_enabled: !!b?.alert_enabled,
    alert_level: b?.alert_level || 'danger',
    home_hidden_cards: Array.isArray(b?.home_hidden_cards) ? b.home_hidden_cards : [],
    ...themeOf(b || {}),
  };
}

export const BLANK_FORM = formFromBranding(null);

/** What differs from the saved settings, with the text settings trimmed as they will be sent. */
export function changedSettings(before: BrandingForm | null, after: BrandingForm) {
  const textKeys: string[] = TEXT_KEYS;
  // The text settings are the ones that hold strings.
  const trimmed = Object.entries(after).map(([key, value]) => [key, textKeys.includes(key) ? (value as string).trim() : value]);
  // changedFields reads `original?.[key]`, so null is handled; its JSDoc-less signature does not say so.
  return changedFields(Object.fromEntries(trimmed), before as BrandingForm);
}
