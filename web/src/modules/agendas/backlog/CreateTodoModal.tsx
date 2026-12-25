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

import React, { useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import ModalDialog from '../../../core/ModalDialog.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { MONTHS } from './agendaRules.js';
import type { FormEvent } from 'react';
import type { TodoContext } from '../types.js';

interface CreateTodoModalProps {
  context: TodoContext | null;
  bodies?: string[];
  onClose: () => void;
  onCreated?: () => void;
}

export default function CreateTodoModal({ context, bodies = [], onClose, onCreated }: CreateTodoModalProps) {
  const [title, setTitle] = useState('');
  const [assignedTo, setAssignedTo] = useState('');
  const [targetBody, setTargetBody] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [recurrence, setRecurrence] = useState('none');
  const [recMonth, setRecMonth] = useState('1');
  const [notes, setNotes] = useState('');
  const [err, setErr] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  useEffect(() => {
    if (context) {
      setTitle(context.title || '');
      setAssignedTo('');
      setTargetBody(context.body || '');
      setTargetDate('');
      setRecurrence('none');
      setRecMonth('1');
      setNotes('');
      setErr(null);
    }
  }, [context]);

  if (!context) return null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!context || busy) return;
    setErr(null);
    setBusy(true);
    try {
      await api('/api/agendas/backlog', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          description: notes.trim(),
          assigned_to: assignedTo.trim(),
          target_body: targetBody,
          target_date: targetDate || null,
          recurrence,
          recurrence_month: recurrence === 'first_agenda_month' ? Number(recMonth) : null,
          source_agenda_id: context.agendaId,
          source_item_id: context.itemId,
        }),
      });
      showToast('Todo created from agenda item', 'ok');
      onCreated?.();
      onClose?.();
    } catch (error) {
      // What a failed request or upload throws is an Error.
      setErr(error as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="create-todo-dialog-title" onClose={onClose}>
      <div className="modal-card sm">
      <div className="modal-header">
        <h2 id="create-todo-dialog-title">Create Todo from Item</h2>
        <button type="button" className="btn sm" aria-label="Close dialog" onClick={onClose}><span aria-hidden="true">✕</span></button>
      </div>
      <p className="muted flush-top">
        Create a tracked follow-up todo linked to this agenda item.
      </p>
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="backlogpage-todo-title">Todo Title (required)</label>
          <input id="backlogpage-todo-title" required value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="backlogpage-assigned-to-optional">Assigned To (optional)</label>
            <input id="backlogpage-assigned-to-optional" placeholder="e.g. City Clerk" value={assignedTo} onChange={(e) => setAssignedTo(e.target.value)} />
          </div>
          <div className="field field-sm">
            <label htmlFor="backlogpage-target-body">Target Body</label>
            <select id="backlogpage-target-body" value={targetBody} onChange={(e) => setTargetBody(e.target.value)}>
              <option value="">Any Body</option>
              {bodies.map(b => <option key={b} value={b}>{b}</option>)}
            </select>
          </div>
        </div>
        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="backlogpage-due-pop-up-date">Due / Pop-Up Date</label>
            <input id="backlogpage-due-pop-up-date" type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} />
          </div>
          <div className="field field-sm">
            <label htmlFor="backlogpage-recurrence">Recurrence</label>
            <select id="backlogpage-recurrence" value={recurrence} onChange={(e) => setRecurrence(e.target.value)}>
              <option value="none">One-time</option>
              <option value="every_agenda">Every Agenda</option>
              <option value="monthly">Monthly</option>
              <option value="quarterly">Quarterly</option>
              <option value="yearly">Yearly</option>
              <option value="first_agenda_month">1st Agenda of Month…</option>
            </select>
          </div>
          {recurrence === 'first_agenda_month' && (
            <div className="field">
              <label htmlFor="backlogpage-month">Month</label>
              <select id="backlogpage-month" value={recMonth} onChange={(e) => setRecMonth(e.target.value)}>
                {MONTHS.slice(1).map((m, idx) => <option key={m} value={idx + 1}>{m}</option>)}
              </select>
            </div>
          )}
        </div>
        <div className="field">
          <label htmlFor="backlogpage-notes">Notes</label>
          <textarea id="backlogpage-notes" rows={2} placeholder="Follow-up details..." value={notes} onChange={(e) => setNotes(e.target.value)} />
        </div>
        <FormError error={err} fields={{ title: 'backlogpage-todo-title', assigned_to: 'backlogpage-assigned-to-optional', target_body: 'backlogpage-target-body', target_date: 'backlogpage-due-pop-up-date', recurrence: 'backlogpage-recurrence', recurrence_month: 'backlogpage-month', description: 'backlogpage-notes' }} />
        <div className="modal-footer">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <BusyButton type="submit" className="btn primary" busy={busy}>Create Todo</BusyButton>
        </div>
      </form>
      </div>
    </ModalDialog>
  );
}
