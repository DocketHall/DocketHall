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
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import LoadError from '../../../core/LoadError.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import useNewAgenda, { BLANK, LAST } from './useNewAgenda.js';
import type { AgendaSummary, MeetingTemplate } from '../types.js';

interface NewAgendaDialogProps {
  bodies: string[];
  templates: MeetingTemplate[];
  agendas: AgendaSummary[];
  onClose: () => void;
  onNavigate: (hash: string) => void;
}

/** The one place to start an agenda. A board that has met gets its next date and the items that come back. */
export default function NewAgendaDialog({ bodies, templates, agendas, onClose, onNavigate }: NewAgendaDialogProps) {
  const open = (id: number) => onNavigate(`#agendas/${id}`);
  const form = useNewAgenda(bodies[0] || '', templates, open);
  const { body, found, fields, source, busy } = form;
  const set = (name: keyof typeof fields) => (e: { target: { value: string } }) => {
    const { value } = e.target;
    form.setTyped((cur) => ({ ...cur, [name]: value }));
  };
  const sameDay = agendas.find((a) => a.body === body && a.meeting_date === fields.meeting_date && !a.cancelled_at);
  // One for a board that was renamed or removed since is offered to all.
  const usable = templates.filter((t) => !t.body || t.body === body || !bodies.includes(t.body));
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="New Agenda" onClose={onClose} busy={busy}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="card-title">New Agenda</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <form onSubmit={form.create}>
          <div className="row gap-below">
            <Field label="Governing Body" className="full-basis" required>
              <select id="agenda-body" value={body} onChange={(e) => form.setBody(e.target.value)}>
                {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
            </Field>
            <Field label="Meeting Name" className="full-basis" required>
              <input id="agenda-title" placeholder="e.g. Regular Meeting" value={fields.title} onChange={set('title')} />
            </Field>
            <Field label="Meeting Date" required>
              <input id="agenda-date" type="date" value={fields.meeting_date} onChange={set('meeting_date')} />
            </Field>
            <Field label="Meeting Time">
              <input id="agenda-time" type="time" value={fields.meeting_time} onChange={set('meeting_time')} />
            </Field>
          </div>
          {sameDay && (
            <p role="status" className="box-info box-pad">
              {body} already has an agenda for this day: {sameDay.title}.{' '}
              <button type="button" className="link-btn" onClick={() => open(sameDay.id)}>Open It</button>
            </p>
          )}
          {form.loadErr && <LoadError message={form.loadErr} onRetry={form.retry} />}
          {(Boolean(found?.items.length) || usable.length > 0) && (
            <div className="field gap-below">
              <label htmlFor="agenda-template">Start With</label>
              <select id="agenda-template" value={source} onChange={(e) => form.pick(e.target.value)}>
                {found && found.items.length > 0 && <option value={LAST}>Items from the last meeting</option>}
                {usable.map((t) => <option key={t.id} value={String(t.id)}>Template: {t.name} ({t.item_count} items)</option>)}
                <option value={BLANK}>A blank agenda</option>
              </select>
            </div>
          )}
          {found && source === LAST && (
            <fieldset className="panel box-pad gap-below">
              <legend className="strong small-text">Items from {found.items_from}</legend>
              <p className="muted small-text flush-top">Items that usually come back are ticked. Attached files are not copied.</p>
              <div className="stack-sm">
                {found.items.map((i) => (
                  <label key={i.id} className="check-option">
                    <input type="checkbox" className="fit-width" checked={form.chosen.has(i.id)} onChange={() => form.toggle(i.id)} />
                    <span>{i.title}{i.section && <span className="muted"> ({i.section})</span>}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {found?.minutes && (
            <label className="check-option gap-below">
              <input type="checkbox" className="fit-width" checked={form.withMinutes} onChange={(e) => form.setWithMinutes(e.target.checked)} />
              <span>Add an item to approve the minutes of {formatDateOnly(found.minutes.meeting_date)}</span>
            </label>
          )}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy || form.loading}>Create Agenda</BusyButton>
            <CloseDialogButton className="btn" />
          </div>
          <FormError error={form.err} fields={{ title: 'agenda-title', meeting_date: 'agenda-date', meeting_time: 'agenda-time', body: 'agenda-body', template_id: 'agenda-template' }} />
        </form>
      </div>
    </ModalDialog>
  );
}
