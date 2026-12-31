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
import { useWatch } from 'react-hook-form';
import Tag from '../../../core/Tag.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import AddName from './AddName.jsx';
import type { ListEditorProps } from './prefsFields.js';

/** Governing bodies an agenda can belong to. */
export default function BodiesEditor({ form, adding, onAdding }: ListEditorProps) {
  const [bodies, takers] = useWatch({ control: form.control, name: ['bodies', 'proposal_bodies'] });
  const setTakesProposals = (name: string, takes: boolean) => (
    form.set('proposal_bodies', form.getValues().bodies.filter((b) => (b === name ? takes : takers.includes(b))))
  );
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
                onClick={(e) => { const restore = holdFocus(e.currentTarget); form.set('bodies', bodies.filter((_, i) => i !== idx)); restore(); }}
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
        value={adding.body}
        onChange={(body) => onAdding({ body })}
        names={bodies}
        onAdd={(name) => {
          form.set('bodies', [...bodies, name]);
          // A council starts as one that takes proposals, as in api/app/modules/agendas/preferences.py.
          setTakesProposals(name, /council/i.test(name));
        }}
      />
      <fieldset className="plain-fieldset gap-below">
        <legend>Bodies that take proposals</legend>
        <p className="muted flush-top small-text">Council and board members can propose an agenda item for an upcoming meeting of these bodies.</p>
        {bodies.map(b => (
          <label key={b} className="check-option">
            <input type="checkbox" checked={takers.includes(b)} onChange={(e) => setTakesProposals(b, e.target.checked)} />
            {b}
          </label>
        ))}
      </fieldset>
    </>
  );
}
