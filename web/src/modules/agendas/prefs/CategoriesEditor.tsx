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
import { holdFocus } from '../../../core/holdFocus.js';
import AddName from './AddName.jsx';
import type { ListEditorProps } from './prefsFields.js';

/** Agenda categories, and which of them publish an agenda. */
export default function CategoriesEditor({ form, adding, onAdding }: ListEditorProps) {
  const categories = useWatch({ control: form.control, name: 'categories' });
  return (
    <>
      <h2 className="panel-title">Agenda Categories</h2>
      <p className="muted flush-top gap-below-sm">
        Categories shown in Manage Agendas. Moving an agenda into a category marked &ldquo;Final&rdquo; publishes it: items can no longer be added or removed, a change to an item&rsquo;s wording marks the agenda Amended, and only an administrator can move it out again.
      </p>
      <div className="stack-md gap-below">
        {categories.map((cat, idx) => (
          <div key={cat.name} className="between box-pad surface">
            <div className="cluster-tight">
              <strong>{cat.name}</strong>
              <label className="check-option">
                <input
                  type="checkbox"
                  aria-label={`Final: ${cat.name}`}
                  className="fit-width"
                  checked={!!cat.warn_on_leave}
                  onChange={(e) => { const { checked } = e.target; form.set('categories', categories.map((c, i) => (i === idx ? { ...c, warn_on_leave: checked } : c))); }}
                />
                <span>Final</span>
              </label>
            </div>
            {categories.length > 1 && (
              <button
                type="button"
                className="btn sm danger"
                aria-label={`Remove ${cat.name || `category ${idx + 1}`}`}
                data-focus-group="pref-category"
                onClick={(e) => { const restore = holdFocus(e.currentTarget); form.set('categories', categories.filter((_, i) => i !== idx)); restore(); }}
              >
                Remove
              </button>
            )}
          </div>
        ))}
      </div>
      <AddName
        kind="category"
        label="Add category"
        hint="Add category (e.g. Archived Agendas)"
        buttonLabel="Add Category"
        value={adding.category}
        onChange={(category) => onAdding({ category })}
        names={categories.map((c) => c.name)}
        onAdd={(name) => {
          form.set('categories', [...categories, { name, warn_on_leave: adding.categoryFinal }]);
          onAdding({ categoryFinal: false });
        }}
        className="row inline-row gap-below"
      >
        <label className="check-option">
          <input type="checkbox" aria-label="Final: new category" className="fit-width" checked={adding.categoryFinal} onChange={(e) => onAdding({ categoryFinal: e.target.checked })} />
          <span>Final</span>
        </label>
      </AddName>
    </>
  );
}
