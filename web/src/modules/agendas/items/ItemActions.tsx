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

import React, { useState } from 'react';
import ActionMenu from '../../../core/ActionMenu.jsx';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useFeature } from '../../../core/features.js';
import { announce } from '../../../core/announce.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import TransferSelect from './TransferSelect.jsx';
import type { Agenda, AgendaItem, AgendaSummary, TodoContext, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface ItemActionsProps {
  agenda: Agenda;
  item: AgendaItem;
  otherAgendas: AgendaSummary[];
  onAgendaUpdated: UpdateAgenda;
  onNavigate: (hash: string) => void;
  onOpenTodoModal: (context: TodoContext) => void;
}

/** One menu for what is seldom done to an item. */
export default function ItemActions({ agenda, item, otherAgendas, onAgendaUpdated, onNavigate, onOpenTodoModal }: ItemActionsProps) {
  const backlogOn = useFeature('agendas', 'backlog');
  const showToast = useToast();
  const final = isAgendaFinalized(agenda);
  const [moving, setMoving] = useState(false);
  const url = `/api/agendas/${agenda.id}/items/${item.id}`;
  const mark = (status: string, label: string) => ({
    label,
    ariaLabel: `${label}: ${item.title}`,
    hidden: (item.revision_status || '') === status,
    onClick: async () => {
      const restore = holdFocus();
      onAgendaUpdated(await api<AgendaDetailOut>(url, { method: 'PATCH', body: JSON.stringify({ revision_status: status }) }));
      announce(`${item.title}: ${label}`);
      restore();
    },
  });
  return (
    <div className="actions shrinkable">
      {moving && (
        <TransferSelect
          otherAgendas={otherAgendas}
          className="item-move-select"
          placeholder={final ? 'Copy to…' : 'Move or copy to…'}
          ariaLabel={`Move or copy item to another agenda: ${item.title}`}
          subjectLabel={`"${item.title}"`}
          onNavigate={onNavigate}
          copyOnly={final}
          onTransfer={async (targetId, copy) => {
            onAgendaUpdated(await api(`${url}/move`, { method: 'POST', body: JSON.stringify({ target_agenda_id: targetId, copy }) }));
            setMoving(false);
          }}
        />
      )}
      <ActionMenu
        label={`More actions for item ${item.title}`}
        focusGroup="item-actions"
        items={[
          {
            label: final ? 'Copy to Another Agenda…' : 'Move or Copy to Another Agenda…',
            ariaLabel: `${final ? 'Copy' : 'Move or Copy'} to Another Agenda: ${item.title}`,
            hidden: !otherAgendas.length || moving,
            onClick: () => setMoving(true),
          },
          backlogOn && {
            label: 'Create Todo',
            ariaLabel: `Create Todo: ${item.title}`,
            onClick: () => onOpenTodoModal({ agendaId: agenda.id, itemId: item.id, title: item.title, body: agenda.body }),
          },
          mark('revised', 'Mark as Revised'),
          mark('addendum', 'Mark as Addendum'),
          mark('', 'Remove the Revised or Addendum Mark'),
          backlogOn && !final && {
            label: 'Move to Backlog',
            ariaLabel: `Move to Backlog: ${item.title}`,
            onClick: async () => {
              const restore = holdFocus();
              onAgendaUpdated(await api(`${url}/move-to-backlog`, { method: 'POST' }));
              showToast(`Moved "${item.title}" to Todos & Backlog`, 'ok');
              restore();
            },
          },
          !final && {
            label: 'Remove Item',
            ariaLabel: `Remove Item: ${item.title}`,
            danger: true,
            onClick: async () => {
              const restore = holdFocus();
              onAgendaUpdated(await api<AgendaDetailOut>(url, { method: 'DELETE' }));
              announce(`Removed item ${item.title}`);
              restore();
            },
          },
        ]}
      />
    </div>
  );
}
