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
import LoadError from '../../../core/LoadError.jsx';
import NotFoundNote from '../../../core/NotFoundNote.jsx';
import { formatDateOnly, formatTime } from '../../../core/api.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import FollowCalendar from './FollowCalendar.jsx';
import MonthGrid from './MonthGrid.jsx';
import { kindLabel } from './labels.js';
import { monthLabel, shiftMonth } from './months.js';
import { useResultAnnouncement } from '../../../public/useResultAnnouncement.js';
import type { CalendarItem } from '../types.js';
import { weekday } from '../../../core/cityTime.js';

function CalendarLegend({ showReservations }: { showReservations: boolean }) {
  return (
    <div className="cluster gap-below small-text" aria-label="Calendar legend">
      <span className="box-info box-pad-sm text-info">Mtg: Meeting</span>
      {showReservations && (
        <span className="box-error box-pad-sm text-error">Booked: Reservation</span>
      )}
      <span className="box-success box-pad-sm text-success">Event: City Event</span>
    </div>
  );
}

function DayDetails({ month, date, items }: { month: string; date: string; items: CalendarItem[] }) {
  const onDay = items.filter((it) => it.event_date === date);

  return (
    <>
      {date && date.startsWith(month) && (
        <section aria-labelledby="cal-day-heading" className="gap-above-sm">
          <h2 id="cal-day-heading" className="panel-title">
            {weekday(date)}, {formatDateOnly(date)}
          </h2>
          {onDay.length === 0 ? (
            <p className="muted flush">Nothing is scheduled on this day.</p>
          ) : (
            <ul className="note-list">
              {onDay.map((it) => (
                <li key={it.uid}>
                  <strong>{kindLabel(it)}:</strong> {it.title}
                  {it.category ? ` — ${it.category}` : ''}
                  {it.start_time ? `, ${formatTime(it.start_time)}` : ''}
                  {it.end_time ? ` to ${formatTime(it.end_time)}` : ''}
                  {it.location ? `, at ${it.location}` : ''}
                  {it.kind === 'event' && it.description && <div className="muted small-text">{it.description}</div>}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}

function MonthEvents({ items }: { items?: CalendarItem[] }) {
  return (
    <>
      {(items || []).filter((it) => it.kind === 'meeting' || it.kind === 'event').length > 0 && (
        <div className="divided">
          <h2 className="panel-title">
            Meetings &amp; City Events This Month
          </h2>
          <div className="stack-sm">
            {(items || [])
              .filter((it) => it.kind === 'meeting' || it.kind === 'event')
              .map((it) => {
                const rawId = String(it.uid || '').split('-')[1];
                return (
                  <div key={it.uid} className="between surface box-pad-sm">
                    <div>
                      <strong>{formatDateOnly(it.event_date)}</strong>
                      {it.start_time ? ` · ${formatTime(it.start_time)}` : ''}
                      {it.end_time ? ` to ${formatTime(it.end_time)}` : ''} — {it.title}
                      {it.location && <div className="muted small-text">{it.location}</div>}
                      {it.kind === 'event' && it.description && <div className="muted small-text">{it.description}</div>}
                    </div>
                    {rawId && (
                      <a
                        className="btn sm"
                        aria-label={`Add to Calendar (.ics): ${it.title} (${formatDateOnly(it.event_date)})`}
                        href={`/api/calendar/public/ics?kind=${encodeURIComponent(it.kind)}&item_id=${encodeURIComponent(rawId)}`}
                      >
                        <span aria-hidden="true">+ </span>Add to Calendar (.ics)
                      </a>
                    )}
                  </div>
                );
              })}
          </div>
        </div>
      )}
    </>
  );
}

export default function CalendarCard({ month, onMonth, date, onDate, items, loading, error, onRetry, noSuchDay, showReservations, boards }: {
  month: string;
  onMonth: (month: string) => void;
  /** The day picked, or ''. */
  date: string;
  onDate: (iso: string) => void;
  items: CalendarItem[];
  loading: boolean;
  error: string;
  onRetry: () => unknown;
  noSuchDay: boolean;
  showReservations: boolean;
  /** Those whose meetings can be followed by themselves. */
  boards: string[];
}) {
  useResultAnnouncement(month, loading || error ? null : `Showing ${monthLabel(month)}`);

  return (
    <div className="card">
      <div className="between gap-below">
        <p className="muted flush">
          Public meetings, community events, and facility availability.
        </p>
        <div className="actions">
          <button type="button" className="btn sm" aria-label="Previous month" onClick={() => onMonth(shiftMonth(month, -1))}>&larr; Previous</button>
          <strong className="min-xs">{monthLabel(month)}</strong>
          <button type="button" className="btn sm" aria-label="Next month" onClick={() => onMonth(shiftMonth(month, 1))}>Next &rarr;</button>
        </div>
      </div>

      {noSuchDay && <NotFoundNote what="day" hint="Choose a day in the calendar." />}
      {/* Stays put while a month loads: redrawn, its coloured chips would look like new messages. */}
      <CalendarLegend showReservations={showReservations} />

      {loading ? (
        <LoadingSkeleton variant="table" label="Loading calendar…" />
      ) : error ? (
        <LoadError what="The calendar" message={error} onRetry={onRetry} />
      ) : (
        <>
          <MonthGrid month={month} items={items} date={date} onDate={onDate} />
          <DayDetails month={month} date={date} items={items} />
        </>
      )}

      <MonthEvents items={items} />
      <FollowCalendar boards={boards} />
    </div>
  );
}
