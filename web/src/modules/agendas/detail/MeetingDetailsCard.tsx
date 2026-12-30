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
import FormError from '../../../core/FormError.jsx';
import { formatDateOnly, formatTime } from '../../../core/api.js';
import { weekday } from '../../../core/cityTime.js';
import MoreDetails from '../MoreDetails.jsx';
import MeetingDetailsForm from './MeetingDetailsForm.jsx';
import type { ComponentProps } from 'react';
import type { Agenda, FormMessage } from '../types.js';

interface MeetingDetailsCardProps extends ComponentProps<typeof MeetingDetailsForm> {
  agenda: Agenda;
  saveMsg: FormMessage;
}

/** Board, date and time on one line, which opens to change them. */
export default function MeetingDetailsCard({ agenda, saveMsg, ...form }: MeetingDetailsCardProps) {
  const day = agenda.meeting_date;
  const when = day ? `${weekday(day)}, ${formatDateOnly(day)}` : 'No date yet';
  const msg = saveMsg.recording ? null : saveMsg;
  return (
    <div className="gap-below">
      <MoreDetails
        className=""
        open={!day || Boolean(msg?.isError)}
        label={<>{[agenda.body, when, formatTime(agenda.meeting_time)].filter(Boolean).join(' · ')} <span className="small-text">(change)</span></>}
      >
        <MeetingDetailsForm {...form} />
      </MoreDetails>
      {msg?.text && !msg.isError && <span className="ok-msg flush">{msg.text}</span>}
      <FormError error={msg?.isError ? (msg.error || msg.text) : null} fields={{ body: 'detail-body-select', meeting_date: 'detail-date-input', meeting_time: 'detail-time-input' }} />
    </div>
  );
}
