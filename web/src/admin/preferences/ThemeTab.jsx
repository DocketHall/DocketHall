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
import { THEME_PRESETS, applyTheme, getThemeContrastWarnings } from '../../core/theme.js';
import ColorField from './ColorField.jsx';
import { COLOR_FIELDS, themeOf } from './settings.js';

export default function ThemeTab({ form, setForm }) {
  return (
    <>
      <h2 className="u-m-0-0-p5rem u-fs-110">Color Theme</h2>
      <p className="muted u-m-0-0-p75rem u-fs-90">
        Customize site-wide colors for both the Public Portal and the Staff Workspace.
      </p>
      <div className="actions u-mb-75">
        <span className="muted u-fs-85">Presets:</span>
        {THEME_PRESETS.map((preset) => (
          <button
            key={preset.id}
            type="button"
            className="btn sm"
            onClick={() => {
              const next = { ...preset.colors };
              setForm((prev) => ({ ...prev, ...next }));
              applyTheme(next);
            }}
          >
            {preset.label}
          </button>
        ))}
      </div>
      <div
        className="u-display-grid u-cols-repeat-auto-fit-minmax-220px-1fr u-gap-75 u-mb-125"
      >
        {COLOR_FIELDS.map(({ key, label }) => (
          <ColorField key={key} colorKey={key} label={label} form={form} setForm={setForm} />
        ))}
      </div>

      <ContrastWarnings warnings={getThemeContrastWarnings(themeOf(form))} />
    </>
  );
}

function ContrastWarnings({ warnings }) {
  if (!warnings.length) return null;
  return (
  <div
    className="banner show u-bg-amber-50 u-border-color-amber-500 u-text-amber-800 u-dir-column u-items-flex-start u-gap-25 u-mb-100"
    role="alert"
  >
    <strong>WCAG 2.1 AA Contrast Warning:</strong>
    <ul className="u-m-0-0-0-1p25rem u-p-0 u-fs-85">
      {warnings.map((w) => <li key={w}>{w}</li>)}
    </ul>
    <span className="u-fs-85">Accent colors that are too light are darkened automatically on the site so buttons and links stay readable.</span>
  </div>
  );
}
