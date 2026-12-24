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
      <div style={{ marginTop: '.95rem' }}>
        <div style={{ fontSize: '.86rem', fontWeight: 600, color: 'var(--cd-steel)', marginBottom: '.45rem' }}>
          Additional Module Permissions (optional{newPerms.length > 0 ? ` — ${newPerms.length} selected` : ''})
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 260px), 1fr))', gap: '.75rem' }}>
          {groupedPerms.map(grp => (
            <fieldset key={grp.id} style={{ margin: 0, minWidth: 0, border: '1px solid var(--cd-slate-200)', borderRadius: '6px', padding: '.6rem .75rem', background: 'var(--cd-slate-50)' }}>
              <legend style={{ float: 'left', width: '100%', padding: 0, fontSize: '.78rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-slate-600)', marginBottom: '.4rem' }}>
                {grp.title}
              </legend>
              <div style={{ clear: 'both', display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
                {grp.items.map(p => (
                  <label key={p.key} style={{ display: 'flex', alignItems: 'flex-start', gap: '.45rem', fontSize: '.84rem', cursor: 'pointer', lineHeight: 1.35 }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto', margin: '0.18rem 0 0', flexShrink: 0 }}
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
