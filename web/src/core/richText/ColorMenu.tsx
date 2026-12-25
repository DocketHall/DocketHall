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
import type { Setter, ToolProps } from '../componentTypes.js';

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

interface ColorMenuProps {
  fieldId: string;
  toolProps: ToolProps;
  open: boolean;
  setOpen: Setter<boolean>;
  selectedColor: string;
  setSelectedColor: (color: string) => void;
  onPick: (color: string) => void;
}

export default function ColorMenu({ fieldId, toolProps, open: colorMenuOpen, setOpen: setColorMenuOpen, selectedColor, setSelectedColor, onPick: applyTextColor }: ColorMenuProps) {
  const colorWrapRef = useRef<HTMLDivElement>(null);
  const colorBtnRef = useRef<HTMLButtonElement>(null);
  const firstSwatchRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!colorMenuOpen) return undefined;
    firstSwatchRef.current?.focus?.();
    const onPointerDown = (e: MouseEvent) => {
      if (colorWrapRef.current && !colorWrapRef.current.contains(e.target as Node)) { // a mouse event's target is a node
        setColorMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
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
    <div ref={colorWrapRef}>
      <button
        ref={colorBtnRef}
        type="button"
        className="btn sm"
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
        <div className="popover from-left" data-escape-layer role="dialog" aria-label="Choose text color">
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
          <div className="cluster-center divided">
            <label htmlFor={`${fieldId}-custom-color`} className="muted-small strong">Custom:</label>
            <input
              id={`${fieldId}-custom-color`}
              type="color"
              value={selectedColor}
              onChange={(e) => setSelectedColor(e.target.value)}
            />
            <button type="button" className="btn sm" onClick={() => applyTextColor(selectedColor)}>Apply</button>
          </div>
        </div>
      )}
    </div>
  );
}
