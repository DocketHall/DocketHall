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

/** A picker and a hex field for one theme color, previewed as it changes. */
export default function ColorField({ colorKey: key, label, form, setForm }) {
  const val = form[key] || DEFAULT_THEME[key];
  // A blank footer color is automatic, so the picker shows what the site will use.
  const shown = key === 'theme_footer_bg' ? footerColor(themeOf(form)) : val;
  const pickerVal = /^#[0-9a-f]{6}$/i.test(shown) ? shown : DEFAULT_THEME[key];
  return (
    <div className="field">
      <label htmlFor={`pref-${key}`}>{label}</label>
      <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem' }}>
        <input
          type="color"
          aria-label={label}
          value={pickerVal}
          onChange={(e) => {
            const next = { ...themeOf(form), [key]: e.target.value };
            setForm((prev) => ({ ...prev, ...next }));
            applyTheme(next);
          }}
          style={{ width: 42, height: 34, padding: 2, cursor: 'pointer', flexShrink: 0 }}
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
