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

export default function NewUserPermissions({ groupedPerms, newPerms, toggleNewPerm }) {
  if (groupedPerms.length === 0) return null;
  return (
      <div className="u-mt-100">
        <div className="u-fs-85 u-fw-600 u-text-steel u-mb-50">
          Additional Module Permissions (optional{newPerms.length > 0 ? ` — ${newPerms.length} selected` : ''})
        </div>
        <div className="u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-75">
          {groupedPerms.map(grp => (
            <fieldset key={grp.id} className="u-m-0 u-minw-0 u-border-1px-solid-slate-200 u-radius-6px u-p-p5rem-p75rem u-bg-slate-50">
              <legend className="u-float-left u-w-full u-p-0 u-fs-80 u-fw-700 u-text-transform-uppercase u-tracking-p04em u-text-slate-600 u-mb-50">
                {grp.title}
              </legend>
              <div className="u-clear-both u-display-flex u-dir-column u-gap-25">
                {grp.items.map(p => (
                  <label key={p.key} className="u-display-flex u-items-flex-start u-gap-50 u-fs-85 u-cursor-pointer u-leading-1p35">
                    <input
                      type="checkbox"
                      className="u-w-auto u-m-p25rem-0-0 u-shrink-0"
                      checked={newPerms.includes(p.key)}
                      onChange={() => toggleNewPerm(p.key)}
                    />
                    <span>{p.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
        </div>
      </div>
  );
}
