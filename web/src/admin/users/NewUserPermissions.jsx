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
      <div className="gap-above">
        <div className="subheading flush-top muted">
          Additional Module Permissions (optional{newPerms.length > 0 ? ` — ${newPerms.length} selected` : ''})
        </div>
        <div className="adm-grid adm-grid-wide">
          {groupedPerms.map(grp => (
            <fieldset key={grp.id} className="shrinkable flush-top flush-bottom surface adm-box">
              <legend className="adm-group-title">
                {grp.title}
              </legend>
              <div className="adm-stack adm-clear">
                {grp.items.map(p => (
                  <label key={p.key} className="adm-choice small-text">
                    <input
                      type="checkbox"
                      className="adm-choice-box"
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
