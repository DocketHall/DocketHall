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
import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import { sharedForm } from './useMeetingDetails.js';
import type { DetailsForm } from './useMeetingDetails.js';

interface MeetingDetailsFormProps {
  form: DetailsForm;
  busy: boolean;
  bodyOpts: string[];
  unreadableTime: string;
}

/** The board, date and time of the meeting. The page shows that they were saved. */
export default function MeetingDetailsForm({ form, busy, bodyOpts, unreadableTime }: MeetingDetailsFormProps) {
  const body = useWatch({ control: form.control, name: 'body' });
  return (
    <Form of={form} {...sharedForm(form)} className="row gap-above-sm">
      <Field label="Governing Body" required>
        <select id="detail-body-select" {...form.register('body')} value={body}>
          {bodyOpts.map(b => <option key={b} value={b}>{b}</option>)}
        </select>
      </Field>
      <Field label="Meeting Date" required>
        <input id="detail-date-input" type="date" {...form.register('meeting_date')} />
      </Field>
      <div className="field">
        <label htmlFor="detail-time-input">Meeting Time</label>
        <input id="detail-time-input" type="time" aria-describedby={unreadableTime ? 'detail-time-hint' : undefined} {...form.register('meeting_time')} />
        {unreadableTime && <span id="detail-time-hint" className="muted small-text">Currently &ldquo;{unreadableTime}&rdquo;; kept unless you pick a time.</span>}
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
    </Form>
  );
}
