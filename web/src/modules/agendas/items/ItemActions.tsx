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
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useFeature } from '../../../core/features.js';
import { announce } from '../../../core/announce.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import TransferSelect from './TransferSelect.jsx';
import type { Agenda, AgendaItem, AgendaSummary, TodoContext, UpdateAgenda } from '../types.js';

interface ItemActionsProps {
  agenda: Agenda;
  item: AgendaItem;
  otherAgendas: AgendaSummary[];
  onAgendaUpdated: UpdateAgenda;
  onNavigate: (hash: string) => void;
  onOpenTodoModal: (context: TodoContext) => void;
}

export default function ItemActions({ agenda, item, otherAgendas, onAgendaUpdated, onNavigate, onOpenTodoModal }: ItemActionsProps) {
  const backlogOn = useFeature('agendas', 'backlog');
  const showToast = useToast();
  const final = isAgendaFinalized(agenda);
  return (
    <div className="actions shrinkable">
      <select
        className="btn sm fit-width"
        aria-label={`Revision status: ${item.title}`}
        title="Saves when changed"
        value={item.revision_status || ''}
        onChange={async (e) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
          method: 'PATCH', body: JSON.stringify({ revision_status: e.target.value }),
        }))}
      >
        <option value="">Ready / Normal</option>
        <option value="revised">Revised</option>
        <option value="addendum">Addendum</option>
      </select>

      <TransferSelect
        otherAgendas={otherAgendas}
        className="item-move-select"
        placeholder="Move/Copy…"
        ariaLabel={`Move or copy item to another agenda: ${item.title}`}
        subjectLabel={`"${item.title}"`}
        onNavigate={onNavigate}
        copyOnly={final}
        onTransfer={async (targetId, copy) => {
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/move`, {
            method: 'POST',
            body: JSON.stringify({ target_agenda_id: targetId, copy }),
          }));
        }}
      />

      {backlogOn && (
        <>
      <button
        type="button"
        className="btn sm"
        aria-label={`Create Todo: ${item.title}`}
        onClick={() => onOpenTodoModal({ agendaId: agenda.id, itemId: item.id, title: item.title, body: agenda.body })}
      >
        Create Todo
      </button>

      {!final && (
      <button
        type="button"
        className="btn sm"
        aria-label={`To Backlog: ${item.title}`}
        data-focus-key={`item-backlog-${item.id}`}
        data-focus-group="item-backlog"
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          if (!(await confirmAction(`Move "${item.title}" out of this agenda and into Todos & Backlog?`))) return;
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}/move-to-backlog`, { method: 'POST' }));
          showToast(`Moved "${item.title}" to Todos & Backlog`, 'ok');
          restore();
        }}
      >
        To Backlog
      </button>
      )}
        </>
      )}

      {!final && (
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Remove Item: ${item.title}`}
        data-focus-key={`item-remove-${item.id}`}
        data-focus-group="item-remove"
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          if (!(await confirmAction(`Remove item "${item.title}" and its documents?`))) return;
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, { method: 'DELETE' }));
          announce(`Removed item ${item.title}`);
          restore();
        }}
      >
        Remove Item
      </button>
      )}
    </div>
  );
}
