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
import BusyButton from '../../../core/BusyButton.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import LoadError from '../../../core/LoadError.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import { formatDateOnly } from '../../../core/api.js';
import useNextMeeting from './useNextMeeting.js';

interface NextMeetingDialogProps {
  bodies: string[];
  onClose: () => void;
  onNavigate: (hash: string) => void;
}

/** Start a board's next agenda from its last one: the date, the items that come back, and the minutes to approve. */
export default function NextMeetingDialog({ bodies, onClose, onNavigate }: NextMeetingDialogProps) {
  const open = (id: number) => { onClose(); onNavigate(`#agendas/${id}`); };
  const next = useNextMeeting(bodies[0] || '', open);
  const { found, fields, setFields, chosen, busy } = next;
  const started = found?.draft?.item_count ? found.draft : null;
  const set = (name: keyof typeof fields) => (e: { target: { value: string } }) => {
    const { value } = e.target;
    setFields((cur) => ({ ...cur, [name]: value }));
  };
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Start Next Meeting" onClose={onClose} busy={busy}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="card-title">Start Next Meeting</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <form onSubmit={next.start}>
          {bodies.length > 1 && (
            <Field label="Governing Body" className="gap-below">
              <select id="next-body" value={next.body} onChange={(e) => next.setBody(e.target.value)}>
                {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
            </Field>
          )}
          {next.loadErr && <LoadError message={next.loadErr} onRetry={next.retry} />}
          {!found && !next.loadErr && <p role="status" className="muted">Loading the last meeting…</p>}
          {found && !found.last && (
            <p role="status">{next.body} has no published meeting to start from. Close this and use <strong>+ New Agenda</strong>.</p>
          )}
          {started && (
            <p role="status">
              The next agenda is already started: {started.title}, {formatDateOnly(found?.meeting_date)}.{' '}
              <button type="button" className="btn sm primary" onClick={() => open(started.id)}>Open It</button>
            </p>
          )}
          {found?.last && !started && (
            <>
              <div className="row gap-below">
                <Field label="Meeting Name" className="field-main" required>
                  <input id="next-title" value={fields.title} onChange={set('title')} />
                </Field>
                <Field label="Meeting Date" required>
                  <input id="next-date" type="date" value={fields.meeting_date} onChange={set('meeting_date')} />
                </Field>
                <Field label="Meeting Time">
                  <input id="next-time" type="time" value={fields.meeting_time} onChange={set('meeting_time')} />
                </Field>
              </div>
              {found.minutes && (
                <label className="check-option gap-below">
                  <input type="checkbox" className="fit-width" checked={next.withMinutes} onChange={(e) => next.setWithMinutes(e.target.checked)} />
                  <span>Add an item to approve the minutes of {formatDateOnly(found.minutes.meeting_date)}</span>
                </label>
              )}
              {found.items.length > 0 && (
                <fieldset className="panel box-pad gap-below">
                  <legend className="strong small-text">Bring over from {found.last.title}</legend>
                  <p className="muted small-text flush-top">Items that usually come back are ticked. Attached files are not copied.</p>
                  <div className="stack-sm">
                    {found.items.map((i) => (
                      <label key={i.id} className="check-option">
                        <input type="checkbox" className="fit-width" checked={chosen.has(i.id)} onChange={() => next.toggle(i.id)} />
                        <span>{i.title}{i.section && <span className="muted"> ({i.section})</span>}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
              <div className="actions">
                <BusyButton type="submit" className="btn primary" busy={busy}>Start Agenda</BusyButton>
                <CloseDialogButton className="btn" />
              </div>
            </>
          )}
          <FormError error={next.err} fields={{ title: 'next-title', meeting_date: 'next-date', meeting_time: 'next-time', body: 'next-body' }} />
        </form>
      </div>
    </ModalDialog>
  );
}
