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

interface CategoriesEditorProps {
  prefs: ReturnType<typeof usePrefsForm>;
}

/** Agenda categories, and which of them finalize an agenda. */
export default function CategoriesEditor({ prefs }: CategoriesEditorProps) {
  const { categories, setCategories, newCatName, setNewCatName, newCatWarn, setNewCatWarn } = prefs;
  return (
    <>
      <h2 className="panel-title">Agenda Categories</h2>
      <p className="muted flush-top gap-below-sm">
        Categories shown in Manage Agendas. Moving an agenda into a category marked &ldquo;Final&rdquo; finalizes and publishes it: its items can no longer be changed, and only an administrator can move it out again.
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
                  onChange={(e) => { const { checked } = e.target; setCategories(prev => prev.map((c, i) => (i === idx ? { ...c, warn_on_leave: checked } : c))); }}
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
                onClick={(e) => { const restore = holdFocus(e.currentTarget); setCategories(prev => prev.filter((_, i) => i !== idx)); restore(); }}
              >
                Remove
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="row inline-row gap-below">
        <div className="field field-lg">
          <label className="labelled-field">
            <span>Add category</span>
            <input aria-label="Add category (e.g. Archived Agendas)"
              placeholder="Add category (e.g. Archived Agendas)"
              value={newCatName}
              onChange={(e) => setNewCatName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  const v = newCatName.trim();
                  if (v && !categories.some(c => c.name === v)) {
                    setCategories(prev => [...prev, { name: v, warn_on_leave: newCatWarn }]);
                  }
                  setNewCatName('');
                  setNewCatWarn(false);
                }
              }}
            />
          </label>
        </div>
        <label className="check-option">
          <input type="checkbox" aria-label="Final: new category" className="fit-width" checked={newCatWarn} onChange={(e) => setNewCatWarn(e.target.checked)} />
          <span>Final</span>
        </label>
        <button
          type="button"
          className="btn sm"
          onClick={() => {
            const v = newCatName.trim();
            if (v && !categories.some(c => c.name === v)) {
              setCategories(prev => [...prev, { name: v, warn_on_leave: newCatWarn }]);
            }
            setNewCatName('');
            setNewCatWarn(false);
          }}
        >
          Add Category
        </button>
      </div>
    </>
  );
}
