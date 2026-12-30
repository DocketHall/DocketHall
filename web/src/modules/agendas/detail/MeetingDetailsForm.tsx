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
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import type { FormEvent } from 'react';
import type useMeetingDetails from './useMeetingDetails.js';

interface MeetingDetailsFormProps extends Pick<ReturnType<typeof useMeetingDetails>, 'details' | 'setDetails'> {
  busy: boolean;
  onSubmit: (e: FormEvent) => void;
  bodyOpts: string[];
  unreadableTime: string;
}

/** The board, date and time of the meeting. The page shows what became of saving them. */
export default function MeetingDetailsForm({
  details, setDetails, busy, onSubmit, bodyOpts, unreadableTime,
}: MeetingDetailsFormProps) {
  return (
    <form
      data-no-unsaved // AgendaDetailPage declares these
      className="row gap-above-sm"
      onSubmit={onSubmit}
    >
      <Field label="Governing Body" required>
        <select id="detail-body-select" value={details.body} onChange={(e) => setDetails({ body: e.target.value })}>
          {bodyOpts.map(b => <option key={b} value={b}>{b}</option>)}
        </select>
      </Field>
      <Field label="Meeting Date" required>
        <input id="detail-date-input" type="date" value={details.meeting_date} onChange={(e) => setDetails({ meeting_date: e.target.value })} />
      </Field>
      <div className="field">
        <label htmlFor="detail-time-input">Meeting Time</label>
        <input id="detail-time-input" type="time" aria-describedby={unreadableTime ? 'detail-time-hint' : undefined} value={details.meeting_time} onChange={(e) => setDetails({ meeting_time: e.target.value })} />
        {unreadableTime && <span id="detail-time-hint" className="muted small-text">Currently &ldquo;{unreadableTime}&rdquo;; kept unless you pick a time.</span>}
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
    </form>
  );
}
