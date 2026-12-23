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
import { holdFocus } from '../../../core/holdFocus.js';

/** Governing bodies an agenda can belong to. */
export default function BodiesEditor({ prefs }) {
  const { bodies, setBodies, newBody, setNewBody } = prefs;
  return (
    <>
      <h2 style={{ margin: '0 0 .4rem', fontSize: '1rem' }}>Governing Bodies</h2>
      <p className="muted" style={{ margin: '0 0 .6rem' }}>
        Bodies available when creating or editing an agenda (e.g. City Council, Parks Committee).
      </p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem', marginBottom: '.65rem' }}>
        {bodies.map((b, idx) => (
          <span key={b} className="badge neutral" style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', padding: '.25rem .55rem', fontSize: '.85rem' }}>
            {b}
            {bodies.length > 1 && (
              <button
                type="button"
                aria-label={`Remove ${b}`}
                style={{ border: 0, background: 'transparent', cursor: 'pointer', fontWeight: 700, minWidth: 24, minHeight: 24, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0, lineHeight: 1 }}
                data-focus-group="pref-body"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); setBodies(prev => prev.filter((_, i) => i !== idx)); restore(); }}
              >
                &times;
              </button>
            )}
          </span>
        ))}
      </div>
      <div className="row" style={{ marginBottom: '1.1rem' }}>
        <div className="field" style={{ minWidth: '220px' }}>
          <label className="labelled-field">
            <span>Add governing body</span>
            <input aria-label="Add governing body (e.g. Finance Committee)"
              placeholder="Add governing body (e.g. Finance Committee)"
              value={newBody}
              onChange={(e) => setNewBody(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  const v = newBody.trim();
                  if (v && !bodies.includes(v)) setBodies(prev => [...prev, v]);
                  setNewBody('');
                }
              }}
            />
          </label>
        </div>
        <button
          type="button"
          className="btn sm"
          onClick={() => {
            const v = newBody.trim();
            if (v && !bodies.includes(v)) setBodies(prev => [...prev, v]);
            setNewBody('');
          }}
        >
          Add Body
        </button>
      </div>
    </>
  );
}
