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
import { COLOR_FIELDS } from './settings.js';
import type { PrefsForm } from './types.js';
import { useThemeColors } from './useThemeColors.js';

export default function ThemeTab({ form }: { form: PrefsForm }) {
  const [colors, setColors] = useThemeColors(form);
  return (
    <>
      <h2 className="panel-title">Color Theme</h2>
      <p className="muted gap-below flush-top">
        Customize site-wide colors for both the Public Portal and the Staff Workspace.
      </p>
      <div className="actions gap-below">
        <span className="muted small-text">Presets:</span>
        {THEME_PRESETS.map((preset) => (
          <button
            key={preset.id}
            type="button"
            className="btn sm"
            onClick={() => {
              const next = { ...preset.colors };
              setColors(next);
              applyTheme(next);
            }}
          >
            {preset.label}
          </button>
        ))}
      </div>
      <div
        className="card-grid gap-below"
      >
        {COLOR_FIELDS.map(({ key, label }) => (
          <ColorField key={key} colorKey={key} label={label} form={form} />
        ))}
      </div>

      <ContrastWarnings warnings={getThemeContrastWarnings(colors)} />
    </>
  );
}

function ContrastWarnings({ warnings }: { warnings: string[] }) {
  if (!warnings.length) return null;
  return (
  <div
    className="banner show tone-warn stack-sm align-top"
    role="alert"
  >
    <strong>WCAG 2.1 AA Contrast Warning:</strong>
    <ul className="indented-list small-text">
      {warnings.map((w) => <li key={w}>{w}</li>)}
    </ul>
    <span className="small-text">Accent colors that are too light are darkened automatically on the site so buttons and links stay readable.</span>
  </div>
  );
}
