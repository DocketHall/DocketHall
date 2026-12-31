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
import RequiredMark from '../../../core/RequiredMark.jsx';
import { api, formatDate } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';
import type { FormEvent } from 'react';
import type { Agenda, UpdateAgenda } from '../types.js';
import { cityMoment } from '../../../core/cityTime.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

/** Publishing an agenda at a later time: setting it, seeing it and cancelling it. */
export default function SchedulePublishing({ agenda, setAgenda }: { agenda: Agenda; setAgenda: UpdateAgenda }) {
  const [when, setWhen] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>('');
  const [message, setMessage] = useState('');
  // The time that was set when the person began to choose another one.
  const [setBefore, keepSetBefore] = useState(agenda.scheduled_publish_at);
  useSpokenMessage(message);

  async function save(time: string, was: Agenda['scheduled_publish_at'], done: string) {
    const restore = holdFocus();
    setErr('');
    setMessage('');
    setBusy(true);
    try {
      setAgenda(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, {
        method: 'PATCH', body: JSON.stringify({ scheduled_publish_at: time }), opened: { scheduled_publish_at: was },
      }));
      setWhen('');
      setMessage(done);
      restore();
    } catch (error) {
      setErr(error);
    } finally {
      setBusy(false);
    }
  }

  const schedule = (e: FormEvent) => {
    e.preventDefault();
    const at = cityMoment(when);
    if (!(at.getTime() > Date.now())) {
      setErr('Choose a date and time that have not passed.');
      return;
    }
    void save(at.toISOString(), setBefore, 'Publishing is scheduled.');
  };

  return (
    <div className="card gap-below">
      <h2 className="flush-top gap-below-sm">Publish Later</h2>
      {agenda.scheduled_publish_at ? (
        <p>
          This agenda will be published on {formatDate(agenda.scheduled_publish_at)}.{' '}
          <BusyButton type="button" className="btn sm" busy={busy} onClick={() => save('', agenda.scheduled_publish_at, 'The schedule is cancelled.')}>
            Cancel Schedule
          </BusyButton>
        </p>
      ) : (
        <p className="muted small-text">Set a time, by the city’s clock, to publish this agenda and email subscribers.</p>
      )}
      <form onSubmit={schedule} className="actions wraps">
        <label className="labelled-field" htmlFor="agenda-publish-at">
          <span>Publish At<RequiredMark /></span>
          <input id="agenda-publish-at" type="datetime-local" required value={when} onChange={(e) => { if (!when) keepSetBefore(agenda.scheduled_publish_at); setWhen(e.target.value); }} />
        </label>
        <BusyButton type="submit" className="btn sm" busy={busy}>Schedule Publishing</BusyButton>
      </form>
      {message && <div className="ok-msg">{message}</div>}
      <FormError error={err} fields={{ scheduled_publish_at: 'agenda-publish-at' }} />
    </div>
  );
}
