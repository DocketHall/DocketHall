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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api, formatDateOnly } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { announce } from '../../../core/announce.js';
import { holdFocus } from '../../../core/holdFocus.js';

/** Put the item on an agenda, mark it done or reopen it, or delete it. */
export default function BacklogItemActions({ it, isDone, agendas, loadAll, onAgendasChanged, onNavigate }) {
  const showToast = useToast();
  return (
    <div className="actions">
      <select
        className="btn sm"
        style={{ width: 'auto' }}
        defaultValue=""
        aria-label={`Assign ${it.title} to agenda`}
        data-focus-group="backlog-assign"
        onChange={async (e) => {
          const val = e.target.value;
          if (!val) return;
          const [mode, idStr] = val.split(':');
          const agendaId = Number(idStr);
          const copy = mode === 'copy';
          const select = e.target;
          const restore = holdFocus(select);
          const agendaTitle = agendas.find((a) => a.id === agendaId)?.title || 'the agenda';
          if (!(await confirmAction({
            message: `${copy ? 'Copy' : 'Add'} "${it.title}" to "${agendaTitle}"?`,
            confirmLabel: copy ? 'Copy' : 'Add',
          }))) { select.value = ''; return; }
          try {
            await api(`/api/agendas/backlog/${it.id}/assign`, {
              method: 'POST',
              body: JSON.stringify({ target_agenda_id: agendaId, copy }),
            });
            showToast(`${copy ? 'Copied' : 'Moved'} "${it.title}" to agenda`, 'ok', {
              label: 'Open',
              onClick: () => onNavigate(`#agendas/${agendaId}`),
            });
            await loadAll();
            onAgendasChanged?.();
            restore();
          } catch (err) {
            showToast(err.message, 'error');
          } finally {
            select.value = '';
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
      </select>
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
          await loadAll();
          announce(`${it.title} ${isDone ? 'reopened' : 'marked done'}`);
          restore();
        }}
      >
        {isDone ? 'Reopen' : 'Mark Done'}
      </button>
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Delete backlog item ${it.title}`}
        data-focus-group="backlog-delete"
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          if (!(await confirmAction(`Delete "${it.title}" from backlog?`))) return;
          await api(`/api/agendas/backlog/${it.id}`, { method: 'DELETE' });
          await loadAll();
          announce(`Deleted ${it.title}`);
          restore();
        }}
      >
        Delete
      </button>
    </div>
  );
}
