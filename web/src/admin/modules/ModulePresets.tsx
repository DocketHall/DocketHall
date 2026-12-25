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
import BusyButton from '../../core/BusyButton.jsx';
import type { ModulePreset } from './types.js';

interface ModulePresetsProps {
  presets: ModulePreset[];
  busyPreset: string;
  handleApplyPreset: (preset: ModulePreset) => void;
}

export default function ModulePresets({ presets, busyPreset, handleApplyPreset }: ModulePresetsProps) {
  return (
    <div className="card">
      <h2>Quick Complexity Presets</h2>
      <p className="muted gap-below flush-top">
        Start simple and grow over time. Applying a preset configures modules and sub-features in one click without deleting any existing data.
      </p>
      <div className="card-grid">
        {presets.map(p => (
          <div
            key={p.id}
            className="panel box-pad stack-md"
          >
            <div>
              <h3 className="plain-heading">{p.label}</h3>
              <div className="muted small-text">{p.description}</div>
              <div className="muted small-text gap-above">
                {p.enabled_modules.length} modules active
              </div>
            </div>
            <BusyButton
              type="button"
              className="btn sm primary card-actions"
              busy={!!busyPreset}
              onClick={() => handleApplyPreset(p)}
            >
              {busyPreset === p.id ? 'Applying…' : `Apply ${p.label}`}
            </BusyButton>
          </div>
        ))}
      </div>
    </div>
  );
}
