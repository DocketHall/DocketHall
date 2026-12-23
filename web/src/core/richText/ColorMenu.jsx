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

import React, { useEffect, useRef } from 'react';

const TEXT_COLOR_PRESETS = [
  { label: 'Crimson', value: '#b91c1c' },
  { label: 'Amber', value: '#b45309' },
  { label: 'Forest', value: '#15803d' },
  { label: 'Teal', value: '#0f766e' },
  { label: 'Navy', value: '#1d4ed8' },
  { label: 'Purple', value: '#6d28d9' },
  { label: 'Slate', value: '#334155' },
  { label: 'Muted', value: '#64748b' },
];

export default function ColorMenu({ fieldId, toolProps, open: colorMenuOpen, setOpen: setColorMenuOpen, selectedColor, setSelectedColor, onPick: applyTextColor }) {
  const colorWrapRef = useRef(null);
  const colorBtnRef = useRef(null);
  const firstSwatchRef = useRef(null);

  useEffect(() => {
    if (!colorMenuOpen) return undefined;
    firstSwatchRef.current?.focus?.();
    const onPointerDown = (e) => {
      if (colorWrapRef.current && !colorWrapRef.current.contains(e.target)) {
        setColorMenuOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setColorMenuOpen(false);
        colorBtnRef.current?.focus?.();
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [colorMenuOpen, setColorMenuOpen]);

  return (
    <div ref={colorWrapRef} className="rte-color-wrap">
      <button
        ref={colorBtnRef}
        type="button"
        className="rte-btn"
        {...toolProps} title="Text Color"
        aria-label="A — Text Color"
        aria-haspopup="dialog"
        aria-expanded={colorMenuOpen}
        onClick={() => setColorMenuOpen((o) => !o)}
      >
        <span style={{ borderBottom: `3px solid ${selectedColor}`, paddingBottom: '1px' }}>A</span>
        <span aria-hidden="true">{' ▾'}</span>
      </button>
      {colorMenuOpen && (
        <div className="rte-color-popover" data-escape-layer role="dialog" aria-label="Choose text color">
          <div className="rte-color-swatches">
            {TEXT_COLOR_PRESETS.map((c, idx) => (
              <button
                key={c.value}
                ref={idx === 0 ? firstSwatchRef : undefined}
                type="button"
                className="rte-color-swatch"
                style={{ background: c.value }}
                title={`${c.label} (${c.value})`}
                aria-label={`${c.label} (${c.value})`}
                onClick={() => applyTextColor(c.value)}
              />
            ))}
          </div>
          <div className="rte-color-custom">
            <label htmlFor={`${fieldId}-custom-color`} style={{ fontSize: '.76rem', color: '#334e68', fontWeight: 600 }}>Custom:</label>
            <input
              id={`${fieldId}-custom-color`}
              type="color"
              value={selectedColor}
              onChange={(e) => setSelectedColor(e.target.value)}
              style={{ width: 28, height: 24, padding: 0, border: '1px solid #64748b', borderRadius: 4, cursor: 'pointer' }}
            />
            <button type="button" className="rte-btn" onClick={() => applyTextColor(selectedColor)}>Apply</button>
          </div>
        </div>
      )}
    </div>
  );
}
