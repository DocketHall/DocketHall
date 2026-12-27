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
import Tag from '../../../core/Tag.jsx';
import { toTimeInputValue, formatDate } from '../../../core/api.js';
import type { Agenda, AgendaLogEntry } from '../types.js';
import { cityMoment } from '../../../core/cityTime.js';
import { inWords } from '../../../core/words.js';

interface AgendaStatusSummaryProps {
  agenda: Agenda;
  showFinalized: boolean;
  logs: AgendaLogEntry[];
  defaultMeetingTime: string;
  postingNoticeHours: number;
}

/** When the agenda was posted, whether that met the notice period, and its status log. */
export default function AgendaStatusSummary({ agenda, showFinalized, logs, defaultMeetingTime, postingNoticeHours }: AgendaStatusSummaryProps) {
  let noticeAudit: { hrs: number; meets: boolean } | null = null;
  if (showFinalized && agenda.finalized_at && agenda.meeting_date) {
    const finMs = new Date(agenda.finalized_at).getTime();
    const timePart = toTimeInputValue(agenda.meeting_time || defaultMeetingTime) || '00:00';
    const mtgMs = cityMoment(`${agenda.meeting_date}T${timePart}`).getTime();
    if (!Number.isNaN(finMs) && !Number.isNaN(mtgMs)) {
      const hrs = Math.floor((mtgMs - finMs) / (1000 * 60 * 60)); // whole hours: 71.5 is not 72
      const meets = postingNoticeHours <= 0 || hrs >= postingNoticeHours;
      noticeAudit = { hrs, meets };
    }
  }
  return (
    <div className="muted small-text gap-below cluster-center">
      {showFinalized && <span>Posted / Finalized: {formatDate(agenda.finalized_at)}</span>}
      {noticeAudit && (
        <Tag tone={noticeAudit.meets ? 'ok' : 'warn'}>
          {noticeAudit.hrs >= 0
            ? `Posted ${noticeAudit.hrs}h before meeting (${noticeAudit.meets ? `Meets ${postingNoticeHours}h notice` : `Under ${postingNoticeHours}h notice`})`
            : 'Posted after meeting start'}
        </Tag>
      )}
      {agenda.amended_at && <span>· Amended: {formatDate(agenda.amended_at)}</span>}
      {logs.length > 0 && (
        <details style={{ display: 'inline-block', marginLeft: showFinalized ? '.4rem' : 0 }}>
          <summary className="text-link">Status Log ({logs.length})</summary>
          <ul className="indented-list small-text">
            {logs.map((ev, i) => (
              <li key={i}>
                {ev.created_at ? formatDate(ev.created_at) : ''} — {inWords('agenda_log', ev.action)}
                {ev.actor ? ` by ${ev.actor}` : ''}
                {ev.note ? ` (${ev.note})` : ''}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
