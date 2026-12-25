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

import React from 'react';
import { DEFAULT_THEME, applyTheme, footerColor } from '../../core/theme.js';
import { themeOf } from './settings.js';
import type { BrandingForm, SetForm, ThemeKey } from './types.js';

interface ColorFieldProps {
  colorKey: ThemeKey;
  label: string;
  form: BrandingForm;
  setForm: SetForm;
}

/** A picker and a hex field for one theme color, previewed as it changes. */
export default function ColorField({ colorKey: key, label, form, setForm }: ColorFieldProps) {
  const val = form[key] || DEFAULT_THEME[key];
  // A blank footer color is automatic, so the picker shows what the site will use.
  const shown = key === 'theme_footer_bg' ? footerColor(themeOf(form)) : val;
  const pickerVal = /^#[0-9a-f]{6}$/i.test(shown) ? shown : DEFAULT_THEME[key];
  return (
    <div className="field">
      <label id={`pref-${key}-label`} htmlFor={`pref-${key}`}>{label}</label>
      <div className="icon-row">
        <input
          type="color"
          aria-labelledby={`pref-${key}-label`}
          value={pickerVal}
          onChange={(e) => {
            const next = { ...themeOf(form), [key]: e.target.value };
            setForm((prev) => ({ ...prev, ...next }));
            applyTheme(next);
          }}
          className="adm-swatch"
        />
        <input
          id={`pref-${key}`}
          value={val}
          placeholder={key === 'theme_footer_bg' ? 'Automatic' : undefined}
          maxLength={7}
          onChange={(e) => {
            const next = { ...themeOf(form), [key]: e.target.value };
            setForm((prev) => ({ ...prev, ...next }));
            if (/^#[0-9a-f]{6}$/i.test(e.target.value)) applyTheme(next);
          }}
        />
      </div>
    </div>
  );
}
