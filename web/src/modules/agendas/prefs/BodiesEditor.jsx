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
      <h2 className="u-m-0-0-p4rem u-fs-100">Governing Bodies</h2>
      <p className="muted u-m-0-0-p6rem">
        Bodies available when creating or editing an agenda (e.g. City Council, Parks Committee).
      </p>
      <div className="u-display-flex u-wrap-wrap u-gap-45 u-mb-65">
        {bodies.map((b, idx) => (
          <span key={b} className="badge neutral u-display-inline-flex u-items-center u-gap-35 u-p-p25rem-p55rem u-fs-85">
            {b}
            {bodies.length > 1 && (
              <button
                type="button"
                aria-label={`Remove ${b}`}
                className="u-border-0 u-bg-transparent u-cursor-pointer u-fw-700 u-minw-24px u-minh-24px u-display-inline-flex u-items-center u-justify-center u-p-0 u-leading-1"
                data-focus-group="pref-body"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); setBodies(prev => prev.filter((_, i) => i !== idx)); restore(); }}
              >
                &times;
              </button>
            )}
          </span>
        ))}
      </div>
      <div className="row u-mb-110">
        <div className="field u-minw-220px">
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
