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
import { toTimeInputValue, formatDate } from '../../../core/api.js';

/** When the agenda was posted, whether that met the notice period, and its status log. */
export default function AgendaStatusSummary({ agenda, showFinalized, logs, defaultMeetingTime, postingNoticeHours }) {
  let noticeAudit = null;
  if (showFinalized && agenda.finalized_at && agenda.meeting_date) {
    const finMs = new Date(agenda.finalized_at).getTime();
    const timePart = toTimeInputValue(agenda.meeting_time || defaultMeetingTime) || '00:00';
    const mtgMs = new Date(`${agenda.meeting_date}T${timePart}:00`).getTime();
    if (!Number.isNaN(finMs) && !Number.isNaN(mtgMs)) {
      const hrs = Math.floor((mtgMs - finMs) / (1000 * 60 * 60)); // whole hours: 71.5 is not 72
      const meets = postingNoticeHours <= 0 || hrs >= postingNoticeHours;
      noticeAudit = { hrs, meets };
    }
  }
  return (
    <div className="muted" style={{ fontSize: '.85rem', marginBottom: '.65rem', display: 'flex', flexWrap: 'wrap', gap: '.45rem', alignItems: 'center' }}>
      {showFinalized && <span>Posted / Finalized: {formatDate(agenda.finalized_at)}</span>}
      {noticeAudit && (
        <span className={`badge ${noticeAudit.meets ? 'active' : 'draft'}`}>
          {noticeAudit.hrs >= 0
            ? `Posted ${noticeAudit.hrs}h before meeting (${noticeAudit.meets ? `Meets ${postingNoticeHours}h notice` : `Under ${postingNoticeHours}h notice`})`
            : 'Posted after meeting start'}
        </span>
      )}
      {agenda.amended_at && <span>· Amended: {formatDate(agenda.amended_at)}</span>}
      {logs.length > 0 && (
        <details style={{ display: 'inline-block', marginLeft: showFinalized ? '.4rem' : 0 }}>
          <summary style={{ cursor: 'pointer', color: 'var(--cd-blue-700)' }}>Status Log ({logs.length})</summary>
          <ul style={{ margin: '.35rem 0 0', paddingLeft: '1.1rem' }}>
            {logs.map((ev, i) => (
              <li key={i}>
                {ev.created_at ? formatDate(ev.created_at) : ''} — {ev.action}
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
