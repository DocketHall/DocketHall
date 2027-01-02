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
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import { announce } from '../../../core/announce.js';
import { holdFocus } from '../../../core/holdFocus.js';
import SelectThenApply from '../../../core/SelectThenApply.jsx';
import type { AgendaSummary, BacklogItem } from '../types.js';

interface BacklogItemActionsProps {
  it: BacklogItem;
  isDone: boolean;
  agendas: AgendaSummary[];
  onNavigate: (hash: string) => void;
}

/** Put the item on an agenda, mark it done or reopen it, or delete it. */
export default function BacklogItemActions({ it, isDone, agendas, onNavigate }: BacklogItemActionsProps) {
  const showToast = useToast();
  return (
    <div className="actions">
      <SelectThenApply
        className="btn sm fit-width"
        label={`Assign ${it.title} to agenda`}
        action="Add"
        data-focus-group="backlog-assign"
        onApply={async (val: string, select: HTMLSelectElement | null) => {
          const [mode, idStr] = val.split(':');
          const agendaId = Number(idStr);
          const copy = mode === 'copy';
          const restore = holdFocus(select);
          try {
            await api(`/api/agendas/backlog/${it.id}/assign`, {
              method: 'POST',
              body: JSON.stringify({ target_agenda_id: agendaId, copy }),
            });
            showToast(`${copy ? 'Copied' : 'Moved'} "${it.title}" to "${agendas.find((a) => a.id === agendaId)?.title || 'the agenda'}"`, 'ok', {
              label: 'Open',
              onClick: () => onNavigate(`#agendas/${agendaId}`),
            });
            await refresh('/api/agendas');
            restore();
          } catch (err) {
            // What a failed request or upload throws is an Error.
            showToast((err as Error).message, 'error');
          }
        }}
      >
        <option value="">Add to Agenda…</option>
        {agendas.length > 0 && (
          <>
            <optgroup label={it.recurrence && it.recurrence !== 'none' ? 'Add Instance to…' : 'Move to…'}>
              {agendas.map(a => (
                <option key={`m-${a.id}`} value={`move:${a.id}`}>
                  {a.meeting_date ? `${a.title} (${formatDateOnly(a.meeting_date)})` : a.title}
                </option>
              ))}
            </optgroup>
            {(!it.recurrence || it.recurrence === 'none') && (
              <optgroup label="Copy to (keep in backlog)…">
                {agendas.map(a => (
                  <option key={`c-${a.id}`} value={`copy:${a.id}`}>
                    {a.meeting_date ? `${a.title} (${formatDateOnly(a.meeting_date)})` : a.title}
                  </option>
                ))}
              </optgroup>
            )}
          </>
        )}
      </SelectThenApply>
      <button
        type="button"
        className="btn sm"
        aria-label={`${isDone ? 'Reopen' : 'Mark Done'} ${it.title}`}
        data-focus-key={`backlog-done-${it.id}`}
        data-focus-group="backlog-done"
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          await api(`/api/agendas/backlog/${it.id}`, {
            method: 'PATCH',
            body: JSON.stringify({ todo_status: isDone ? 'open' : 'done' }),
          });
          await refresh('/api/agendas');
          announce(`${it.title} ${isDone ? 'reopened' : 'marked done'}`);
          restore();
        }}
      >
        {isDone ? 'Reopen' : 'Mark Done'}
      </button>
      {it.source_item_id && (
        <button
          type="button"
          className="btn sm"
          aria-label={`${it.council_sees ? 'Hide from Council' : 'Show to Council'}: ${it.title}`}
          data-focus-key={`backlog-council-${it.id}`}
          data-focus-group="backlog-council"
          onClick={async (e) => {
            const restore = holdFocus(e.currentTarget);
            await api(`/api/agendas/backlog/${it.id}`, { method: 'PATCH', body: JSON.stringify({ council_sees: !it.council_sees }) });
            await refresh('/api/agendas');
            announce(it.council_sees ? `${it.title} is for staff only` : `Council members now see ${it.title}`);
            restore();
          }}
        >
          {it.council_sees ? 'Hide from Council' : 'Show to Council'}
        </button>
      )}
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Delete backlog item ${it.title}`}
        data-focus-group="backlog-delete"
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          await api(`/api/agendas/backlog/${it.id}`, { method: 'DELETE' });
          await refresh('/api/agendas');
          announce(`Deleted ${it.title}`);
          restore();
        }}
      >
        Delete
      </button>
    </div>
  );
}
