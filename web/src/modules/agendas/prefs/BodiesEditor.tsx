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
import Tag from '../../../core/Tag.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import AddName from './AddName.jsx';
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
          <Tag key={b} className="icon-label">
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
          </Tag>
        ))}
      </div>
      <AddName
        kind="body"
        label="Add governing body"
        hint="Add governing body (e.g. Finance Committee)"
        buttonLabel="Add Body"
        value={newBody}
        onChange={setNewBody}
        names={bodies}
        onAdd={(name) => setBodies(prev => [...prev, name])}
      />
    </>
  );
}
