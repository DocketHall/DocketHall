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
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';
import type { Agenda, UpdateAgenda } from '../types.js';
import { cityMoment } from '../../../core/cityTime.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

/** Publishing an agenda at a later time: setting it, seeing it and cancelling it. */
export default function SchedulePublishing({ agenda, setAgenda }: { agenda: Agenda; setAgenda: UpdateAgenda }) {
  const [cancelling, setCancelling] = useState(false);
  const [message, setMessage] = useState('');
  // The time that was set when the person began to choose another one.
  const [setBefore, keepSetBefore] = useState(agenda.scheduled_publish_at);
  useSpokenMessage(message);

  const save = (time: string, was: Agenda['scheduled_publish_at']) => api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, {
    method: 'PATCH', body: JSON.stringify({ scheduled_publish_at: time }), opened: { scheduled_publish_at: was },
  });

  const form = useAppForm({
    values: { scheduled_publish_at: '' },
    record: agenda.id,
    blankAfter: true,
    send: async ({ scheduled_publish_at }) => {
      setMessage('');
      const at = cityMoment(scheduled_publish_at);
      if (!(at.getTime() > Date.now())) throw new Error('Choose a date and time that have not passed.');
      const restore = holdFocus();
      return { updated: await save(at.toISOString(), setBefore), restore };
    },
    done: ({ updated, restore }) => {
      setAgenda(updated);
      setMessage('Publishing is scheduled.');
      restore();
    },
  });

  const cancel = async () => {
    const restore = holdFocus();
    form.setError(null);
    setMessage('');
    setCancelling(true);
    try {
      setAgenda(await save('', agenda.scheduled_publish_at));
      form.startOver();
      setMessage('The schedule is cancelled.');
      restore();
    } catch (err) {
      form.setError(err);
    } finally {
      setCancelling(false);
    }
  };

  const when = form.register('scheduled_publish_at');
  const busy = cancelling || form.busy;
  return (
    <div className="card gap-below">
      <h2 className="flush-top gap-below-sm">Publish Later</h2>
      {agenda.scheduled_publish_at ? (
        <p>
          This agenda will be published on {formatDate(agenda.scheduled_publish_at)}.{' '}
          <BusyButton type="button" className="btn sm" busy={busy} onClick={cancel}>
            Cancel Schedule
          </BusyButton>
        </p>
      ) : (
        <p className="muted small-text">Set a time, by the city’s clock, to publish this agenda and email subscribers.</p>
      )}
      <Form of={form} className="actions wraps">
        <label className="labelled-field" htmlFor="agenda-publish-at">
          <span>Publish At<RequiredMark /></span>
          <input
            id="agenda-publish-at"
            type="datetime-local"
            required
            {...when}
            onChange={(e) => {
              if (!form.getValues().scheduled_publish_at) keepSetBefore(agenda.scheduled_publish_at);
              return when.onChange(e);
            }}
          />
        </label>
        <BusyButton type="submit" className="btn sm" busy={busy}>Schedule Publishing</BusyButton>
      </Form>
      {message && <div className="ok-msg">{message}</div>}
    </div>
  );
}
