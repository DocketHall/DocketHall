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
import Tag from '../../core/Tag.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import type { AdminModule, ModuleFeature } from './types.js';

interface ModuleRowProps {
  m: AdminModule;
  isOpen: boolean;
  busyIds: Set<string>;
  onToggleExpanded: () => void;
  handleToggle: (mod: AdminModule) => void;
  handleFeatureToggle: (mod: AdminModule, feature: ModuleFeature) => void;
}

/** A module's row, and the row of its capabilities when it is open. */
export default function ModuleRow({ m, isOpen, busyIds, onToggleExpanded, handleToggle, handleFeatureToggle }: ModuleRowProps) {
  const feats = Array.isArray(m.features) ? m.features : [];
  const onCount = feats.filter(f => f.enabled).length;
    return (
    <>
      <tr>
        <td data-label="Module">
          <div className="icon-row">
            <ServiceIcon id={m.id} size={18} badge />
            <div>
              <strong>{m.name}</strong>
              <div className="muted small-text">{m.id}</div>
            </div>
          </div>
        </td>
        <td data-label="Description">{m.description}</td>
        <td data-label="Sub-Features">
          {feats.length > 0 ? (
            <button
              type="button"
              className="btn sm"
              aria-expanded={isOpen}
              aria-label={`${isOpen ? 'Hide' : 'Configure'} (${onCount}/${feats.length}): ${m.name} capabilities, ${onCount} of ${feats.length} on`}
              onClick={onToggleExpanded}
            >
              {isOpen ? 'Hide' : 'Configure'} ({onCount}/{feats.length})
            </button>
          ) : (
            <span className="muted small-text">Standard</span>
          )}
        </td>
        <td data-label="Status">
          <Tag tone={m.enabled ? 'ok' : 'danger'}>
            {m.enabled ? 'Enabled' : 'Disabled'}
          </Tag>
        </td>
        <td data-label="Action">
          <BusyButton
            type="button"
            className={`btn sm${m.enabled ? ' danger' : ' primary'}`}
            aria-label={`${m.enabled ? 'Disable' : 'Enable'} ${m.name}`}
            busy={busyIds.has(m.id)}
            onClick={() => handleToggle(m)}
          >
            {m.enabled ? 'Disable' : 'Enable'}
          </BusyButton>
        </td>
      </tr>
      {isOpen && feats.length > 0 && (
        <tr>
          <td colSpan={5} className="surface">
            <div className="strong small-text gap-below">
              {m.name} Capabilities {!m.enabled && <span className="muted">(module currently disabled)</span>}
            </div>
            <div className="card-grid">
              {feats.map(f => (
                <label
                  key={f.key}
                  className="check-option align-top panel box-pad"
                >
                  <input
                    type="checkbox"
                    checked={!!f.enabled}
                    disabled={busyIds.has(`${m.id}:${f.key}`)}
                    onChange={() => handleFeatureToggle(m, f)}
                  />
                  <div>
                    <div className="strong small-text">{f.label}</div>
                    {f.description && (
                      <div className="muted small-text">{f.description}</div>
                    )}
                  </div>
                </label>
              ))}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
