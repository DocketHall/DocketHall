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
import { useWatch } from 'react-hook-form';
import { formatDateOnly, toTimeInputValue } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import LoadError from '../../../core/LoadError.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import { useApi } from '../../../core/useApi.js';
import { useCreateAgenda } from './useCreateAgenda.js';
import type { NextMeetingOut } from '../../../core/apiTypes/index.js';
import type { AgendaSummary, MeetingTemplate } from '../types.js';

/** What to start with: the items of the board's last meeting, nothing, or the number of a template. */
const LAST = 'last';
const BLANK = 'blank';

/** What the server suggests for the board's next meeting, as the form holds it. */
const suggested = (found?: NextMeetingOut) => ({
  title: found?.title || '',
  meeting_date: found?.meeting_date || '',
  meeting_time: toTimeInputValue(found?.meeting_time || ''),
  start_with: found?.items.length ? LAST : BLANK,
  // The last meeting's own item about minutes gives way to the one for the minutes that wait now.
  item_ids: (found?.items || []).filter((i) => i.standing && !(found?.minutes && /minutes/i.test(i.title))).map((i) => i.id),
  with_minutes: Boolean(found?.minutes),
});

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
  const [wanted, setWanted] = useState(bodies[0]);
  // A board may have been renamed or removed since the page was opened.
  const body = (bodies.includes(wanted) ? wanted : bodies[0]) || '';
  const { data: found, error: loadErr, reload } = useApi<NextMeetingOut>(
    `/api/agendas/next-meeting?body=${encodeURIComponent(body)}`, { once: true, fallback: 'The last meeting could not be loaded.' },
  );
  const { create, finish } = useCreateAgenda();
  const values = suggested(found);
  const form = useAppForm({
    values,
    send: ({ title, meeting_date, meeting_time, start_with, item_ids }) => create(
      { title: title.trim(), meeting_date, meeting_time, body },
      start_with === LAST ? { item_ids } : { template_id: templates.find((t) => String(t.id) === start_with)?.id ?? null },
    ),
    done: async (made, { with_minutes }) => {
      await finish(made, with_minutes ? found?.minutes?.id : undefined);
      open(made.id);
    },
  });
  const [day, source, chosen] = useWatch({ control: form.control, name: ['meeting_date', 'start_with', 'item_ids'] });

  const timeOf = (start: string) => toTimeInputValue(templates.find((t) => String(t.id) === start)?.meeting_time) || values.meeting_time;

  /** The time follows the choice, unless the person gave one. */
  const startWith = (next: string) => {
    const time = form.getValues().meeting_time;
    if (!time || time === timeOf(source)) form.set('meeting_time', timeOf(next));
    form.set('start_with', next);
  };

  /** What was typed stays for another board. What was chosen from the last meeting of this one does not. */
  const chooseBody = (next: string) => {
    startWith(values.start_with);
    form.set('item_ids', values.item_ids);
    form.set('with_minutes', values.with_minutes);
    form.setError(null);
    setWanted(next);
  };

  const sameDay = agendas.find((a) => a.body === body && a.meeting_date === day && !a.cancelled_at);
  // One for a board that was renamed or removed since is offered to all.
  const usable = templates.filter((t) => !t.body || t.body === body || !bodies.includes(t.body));
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="New Agenda" onClose={onClose} busy={form.busy}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="card-title">New Agenda</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <Form of={form} fields={{ body: 'agenda-body', template_id: 'agenda-template' }}>
          <div className="row gap-below">
            <Field label="Governing Body" className="full-basis" required>
              <select id="agenda-body" value={body} onChange={(e) => chooseBody(e.target.value)}>
                {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
            </Field>
            <Field label="Meeting Name" className="full-basis" required>
              <input id="agenda-title" placeholder="e.g. Regular Meeting" {...form.register('title')} />
            </Field>
            <Field label="Meeting Date" required>
              <input id="agenda-date" type="date" {...form.register('meeting_date')} />
            </Field>
            <Field label="Meeting Time">
              <input id="agenda-time" type="time" {...form.register('meeting_time')} />
            </Field>
          </div>
          {sameDay && (
            <p role="status" className="box-info box-pad">
              {body} already has an agenda for this day: {sameDay.title}.{' '}
              <button type="button" className="link-btn" onClick={() => open(sameDay.id)}>Open It</button>
            </p>
          )}
          {loadErr && <LoadError message={loadErr} onRetry={reload} />}
          {(Boolean(found?.items.length) || usable.length > 0) && (
            <div className="field gap-below">
              <label htmlFor="agenda-template">Start the Agenda With</label>
              <select id="agenda-template" value={source} onChange={(e) => startWith(e.target.value)}>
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
                    <input
                      type="checkbox"
                      className="fit-width"
                      checked={chosen.includes(i.id)}
                      onChange={(e) => form.set('item_ids', e.target.checked ? [...chosen, i.id] : chosen.filter((id) => id !== i.id))}
                    />
                    <span>{i.title}{i.section && <span className="muted"> ({i.section})</span>}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {found?.minutes && (
            <label className="check-option gap-below">
              <input type="checkbox" className="fit-width" {...form.register('with_minutes')} />
              <span>Add an item to approve the minutes of {formatDateOnly(found.minutes.meeting_date)}</span>
            </label>
          )}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy || (!found && !loadErr)}>Create Agenda</BusyButton>
            <CloseDialogButton className="btn" />
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
