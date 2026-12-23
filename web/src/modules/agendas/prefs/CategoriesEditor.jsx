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
      <h2 style={{ margin: '1rem 0 .4rem', fontSize: '1rem' }}>Agenda Categories</h2>
      <p className="muted" style={{ margin: '0 0 .6rem' }}>
        Categories shown in Manage Agendas. Moving an agenda into a category marked &ldquo;Final&rdquo; finalizes and publishes it: its items can no longer be changed, and only an administrator can move it out again.
      </p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', marginBottom: '.65rem' }}>
        {categories.map((cat, idx) => (
          <div key={cat.name} className="between" style={{ padding: '.45rem .65rem', background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: '6px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
              <strong>{cat.name}</strong>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.85rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  aria-label={`Final: ${cat.name}`}
                  style={{ width: 'auto' }}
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
      <div className="row" style={{ marginBottom: '1.1rem', alignItems: 'center' }}>
        <div className="field" style={{ minWidth: '220px' }}>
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
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontSize: '.88rem', cursor: 'pointer' }}>
          <input type="checkbox" aria-label="Final: new category" style={{ width: 'auto' }} checked={newCatWarn} onChange={(e) => setNewCatWarn(e.target.checked)} />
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
