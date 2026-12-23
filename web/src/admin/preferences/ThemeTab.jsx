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
      <h2 style={{ margin: '0 0 .4rem', fontSize: '1.05rem' }}>Color Theme</h2>
      <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
        Customize site-wide colors for both the Public Portal and the Staff Workspace.
      </p>
      <div className="actions" style={{ marginBottom: '.85rem' }}>
        <span className="muted" style={{ fontSize: '.85rem' }}>Presets:</span>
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
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: '.75rem',
          marginBottom: '1.25rem',
        }}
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
    className="banner show"
    role="alert"
    style={{
      background: 'var(--cd-amber-50)',
      borderColor: 'var(--cd-amber-500)',
      color: 'var(--cd-amber-800)',
      flexDirection: 'column',
      alignItems: 'flex-start',
      gap: '.35rem',
      marginBottom: '1rem',
    }}
  >
    <strong>WCAG 2.1 AA Contrast Warning:</strong>
    <ul style={{ margin: '0 0 0 1.2rem', padding: 0, fontSize: '.86rem' }}>
      {warnings.map((w) => <li key={w}>{w}</li>)}
    </ul>
    <span style={{ fontSize: '.84rem' }}>Accent colors that are too light are darkened automatically on the site so buttons and links stay readable.</span>
  </div>
  );
}
