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
import { handleTabListKeyDown, tabAttrs } from '../a11y.js';

export default function AccountTabs({ tab, setTab, parts, data }) {
  const countOf = (list) => (data[list] || []).length;
  return (
    <div className="card" style={{ padding: '.6rem .8rem' }}>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
        <div className="tabs" style={{ marginBottom: 0 }} role="tablist" aria-label="Account settings sections" onKeyDown={handleTabListKeyDown}>
          {[
            ['all', 'All Activity'],
            ...parts.flatMap(({ tab: own }) => (own ? [[own.id, `${own.label} (${countOf(own.list)})`]] : [])),
            ['bills', `Bills & Citations (${countOf('bills')})`],
            ['forms', `Forms & Alerts (${countOf('form_submissions') + countOf('subscriptions')})`],
          ].map(([id, label]) => (
            <button role="tab" aria-selected={tab === id} {...tabAttrs('account', id, tab)} tabIndex={tab === id ? 0 : -1}
              key={id}
              type="button"
              className={`btn sm${tab === id ? ' active' : ''}`}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </div>
        <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
          {parts.map(({ moduleId, shortcut }) => shortcut && <a key={moduleId} className="btn sm" href={shortcut.href}>{shortcut.label}</a>)}
        </div>
      </div>
    </div>
  );
}
