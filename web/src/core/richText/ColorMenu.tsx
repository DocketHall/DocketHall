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
import Popover from '../Popover.jsx';
import type { ToolProps } from '../componentTypes.js';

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
  selectedColor: string;
  setSelectedColor: (color: string) => void;
  onPick: (color: string) => void;
}

export default function ColorMenu({ fieldId, toolProps, selectedColor, setSelectedColor, onPick }: ColorMenuProps) {
  return (
    <Popover
      name="Choose text color"
      // Against the whole toolbar, so that it stays on the screen of a phone.
      around=""
      className="popover from-left"
      button={{ className: 'btn sm', ...toolProps, title: 'Text Color', 'aria-label': 'A — Text Color' }}
      label={(
        <>
          <span style={{ borderBottom: `3px solid ${selectedColor}`, paddingBottom: '1px' }}>A</span>
          <span aria-hidden="true">{' ▾'}</span>
        </>
      )}
    >
      {(close) => {
        const pick = (color: string) => { close(); onPick(color); };
        return (
          <>
            <div className="rte-color-swatches">
              {TEXT_COLOR_PRESETS.map((c) => (
                <button
                  key={c.value}
                  type="button"
                  className="rte-color-swatch"
                  style={{ background: c.value }}
                  title={`${c.label} (${c.value})`}
                  aria-label={`${c.label} (${c.value})`}
                  onClick={() => pick(c.value)}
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
              <button type="button" className="btn sm" onClick={() => pick(selectedColor)}>Apply</button>
            </div>
          </>
        );
      }}
    </Popover>
  );
}
