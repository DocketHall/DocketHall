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
import type { AudienceData } from './types.js';

export function AudiencePicker({
  audiences,
  selected,
  onToggle,
}: {
  audiences: AudienceData;
  selected: string[];
  onToggle: (id: string) => void;
}) {
  return (
    <div className="row">
      <fieldset className="field field-main surface box-pad">
        <legend><strong>Mailing Lists</strong></legend>
        <div className="list-grid gap-above">
          {audiences.lists.map((item) => (
            <label key={item.id} className="check-row">
              <input
                type="checkbox"
                checked={selected.includes(item.id)}
                onChange={() => onToggle(item.id)}
              />
              <span>{item.label} <span className="muted">({item.count})</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      {audiences.groups.length > 0 && (
        <fieldset className="field field-main surface box-pad">
          <legend><strong>DocketHall Groups</strong></legend>
          <div className="list-grid gap-above">
            {audiences.groups.map((item) => (
              <label key={item.id} className="check-row">
                <input
                  type="checkbox"
                  checked={selected.includes(item.id)}
                  onChange={() => onToggle(item.id)}
                />
                <span>{item.label} <span className="muted">({item.count})</span></span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
    </div>
  );
}
