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
import { api, formatDateOnly } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { recurrenceLabel } from './agendaRules.js';
import type { BacklogItem } from '../types.js';

interface BacklogItemHeadingProps {
  it: BacklogItem;
  isDone: boolean;
  isDue: boolean | string | null;
}

export default function BacklogItemHeading({ it, isDone, isDue }: BacklogItemHeadingProps) {
  return (
    <div>
      <h2 className="plain-heading">
        <InlineEditable
          value={it.title}
          required
          style={{ fontWeight: 700, fontSize: '1rem', textDecoration: isDone ? 'line-through' : 'none' }}
          title={`Click to edit title of ${it.title}`}
          onSave={async (next, was) => {
            await api(`/api/agendas/backlog/${it.id}`, { method: 'PATCH', body: JSON.stringify({ title: next }), opened: { title: was } });
            await refresh('/api/agendas');
          }}
        />
      </h2>
      <div className="cluster-center gap-above-sm">
        <Tag tone={isDone ? 'ok' : (isDue ? 'danger' : 'warn')}>
          {isDone ? 'Done' : (isDue ? 'Due' : 'Open')}
        </Tag>
        <Tag>{recurrenceLabel(it)}</Tag>
        {it.council_sees && <Tag tone="info">Council sees it</Tag>}
        {it.target_body && <Tag tone="info">{it.target_body}</Tag>}
        <Tag className="icon-label">
          <span>Folder:</span>
          <InlineEditable
            value={it.folder || ''}
            placeholder="Unfiled"
            title={`Click to edit folder of ${it.title}`}
            onSave={async (next, was) => {
              await api(`/api/agendas/backlog/${it.id}`, { method: 'PATCH', body: JSON.stringify({ folder: next }), opened: { folder: was } });
              await refresh('/api/agendas');
            }}
          />
        </Tag>
        {it.target_date && <span className="muted small-text">Due: {formatDateOnly(it.target_date)}</span>}
        {it.assigned_to && <span className="muted small-text">Assigned: {it.assigned_to}</span>}
        {it.section && <span className="muted small-text">Section: {it.section}</span>}
      </div>
    </div>
  );
}
