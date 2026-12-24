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

/** Agenda categories, and which of them finalize an agenda. */
export default function CategoriesEditor({ prefs }) {
  const { categories, setCategories, newCatName, setNewCatName, newCatWarn, setNewCatWarn } = prefs;
  return (
    <>
      <h2 className="u-m-1rem-0-p4rem u-fs-100">Agenda Categories</h2>
      <p className="muted u-m-0-0-p6rem">
        Categories shown in Manage Agendas. Moving an agenda into a category marked &ldquo;Final&rdquo; finalizes and publishes it: its items can no longer be changed, and only an administrator can move it out again.
      </p>
      <div className="u-display-flex u-dir-column u-gap-40 u-mb-65">
        {categories.map((cat, idx) => (
          <div key={cat.name} className="between u-p-p45rem-p65rem u-bg-slate-50 u-border-1px-solid-slate-200 u-radius-6px">
            <div className="u-display-flex u-items-center u-gap-75 u-wrap-wrap">
              <strong>{cat.name}</strong>
              <label className="u-display-inline-flex u-items-center u-gap-35 u-fs-85 u-cursor-pointer">
                <input
                  type="checkbox"
                  aria-label={`Final: ${cat.name}`}
                  className="u-w-auto"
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
      <div className="row u-mb-110 u-items-center">
        <div className="field u-minw-220px">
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
        <label className="u-display-inline-flex u-items-center u-gap-40 u-fs-88 u-cursor-pointer">
          <input type="checkbox" aria-label="Final: new category" className="u-w-auto" checked={newCatWarn} onChange={(e) => setNewCatWarn(e.target.checked)} />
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
