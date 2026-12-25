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
import type usePrefsForm from './usePrefsForm.js';

interface BodiesEditorProps {
  prefs: ReturnType<typeof usePrefsForm>;
}

/** Governing bodies an agenda can belong to. */
export default function BodiesEditor({ prefs }: BodiesEditorProps) {
  const { bodies, setBodies, newBody, setNewBody } = prefs;
  return (
    <>
      <h2 className="panel-title">Governing Bodies</h2>
      <p className="muted flush-top gap-below-sm">
        Bodies available when creating or editing an agenda (e.g. City Council, Parks Committee).
      </p>
      <div className="cluster gap-below">
        {bodies.map((b, idx) => (
          <span key={b} className="badge neutral icon-label">
            {b}
            {bodies.length > 1 && (
              <button
                type="button"
                aria-label={`Remove ${b}`}
                className="icon-button"
                data-focus-group="pref-body"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); setBodies(prev => prev.filter((_, i) => i !== idx)); restore(); }}
              >
                &times;
              </button>
            )}
          </span>
        ))}
      </div>
      <div className="row gap-below">
        <div className="field field-lg">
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
