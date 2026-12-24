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
import { api, formatDateOnly } from '../../../core/api.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { recurrenceLabel } from './agendaRules.js';

export default function BacklogItemHeading({ it, isDone, isDue, loadAll, onAgendasChanged }) {
  return (
    <div>
      <InlineEditable
        value={it.title}
        required
        style={{ fontWeight: 700, fontSize: '1rem', textDecoration: isDone ? 'line-through' : 'none' }}
        title={`Click to edit title of ${it.title}`}
        onSave={async (next) => {
          await api(`/api/agendas/backlog/${it.id}`, { method: 'PATCH', body: JSON.stringify({ title: next }) });
          await loadAll();
        }}
      />
      <div className="u-display-flex u-gap-40 u-wrap-wrap u-mt-30 u-items-center">
        <span className={`badge ${isDone ? 'active' : (isDue ? 'disabled' : 'draft')}`}>
          {isDone ? 'Done' : (isDue ? 'Due' : 'Open')}
        </span>
        <span className="badge neutral">{recurrenceLabel(it)}</span>
        {it.target_body && <span className="badge text">{it.target_body}</span>}
        <span className="badge u-bg-slate-100 u-text-slate-700 u-display-inline-flex u-items-center u-gap-4px">
          <span>Folder:</span>
          <InlineEditable
            value={it.folder || ''}
            placeholder="Unfiled"
            title={`Click to edit folder of ${it.title}`}
            onSave={async (next) => {
              await api(`/api/agendas/backlog/${it.id}`, { method: 'PATCH', body: JSON.stringify({ folder: next }) });
              await loadAll();
            onAgendasChanged?.();
            }}
          />
        </span>
        {it.target_date && <span className="muted u-fs-85">Due: {formatDateOnly(it.target_date)}</span>}
        {it.assigned_to && <span className="muted u-fs-85">Assigned: {it.assigned_to}</span>}
        {it.section && <span className="muted u-fs-85">Section: {it.section}</span>}
      </div>
    </div>
  );
}
