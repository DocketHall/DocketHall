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


import React, { useId } from 'react';

/** Each document asked for, whether it has been added, and a button to add it. */
export default function DocumentChecklist({ items, onFiles, disabled = false }) {
  const id = useId();
  if (!items.length) return null;
  return (
    <ul className="doc-list" aria-label="Document checklist">
      {items.map((item, idx) => (
        <li key={item.name}>
          <span>
            <span className={`badge ${item.done ? 'neutral' : 'draft'}`}>
              {item.done ? '✓ Added' : 'Not added'}
            </span>{' '}
            <span className="document-title">{item.name}</span>{' '}
            <span className="muted">({item.required ? 'Required' : 'Optional'})</span>
            {item.note && <span className="muted"> {item.note}</span>}
          </span>
          <div className="actions">
            <input
              id={`${id}-${idx}`}
              type="file"
              multiple
              hidden
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                e.target.value = '';
                if (files.length) onFiles(item, files);
              }}
            />
            <button type="button" className="btn sm" disabled={disabled} aria-label={`Add file for ${item.name}`} onClick={() => document.getElementById(`${id}-${idx}`)?.click()}>
              Add File
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
