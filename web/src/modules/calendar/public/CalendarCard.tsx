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
import MonthGrid from './MonthGrid.jsx';
import { kindLabel } from './labels.js';
import type { useCalendarData } from './useCalendarData.js';
import type { CalendarItem } from '../types.js';
import { weekday } from '../../../core/cityTime.js';

type Calendar = ReturnType<typeof useCalendarData>;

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

function DayDetails({ calendar }: { calendar: Calendar }) {
  const { month, evDate, itemsByDay } = calendar;

  return (
    <>
      {evDate && evDate.startsWith(month) && (
        <section aria-labelledby="cal-day-heading" className="gap-above-sm">
          <h2 id="cal-day-heading" className="panel-title">
            {weekday(evDate)}, {formatDateOnly(evDate)}
          </h2>
          {(itemsByDay[evDate] || []).length === 0 ? (
            <p className="muted flush">Nothing is scheduled on this day.</p>
          ) : (
            <ul className="note-list">
              {itemsByDay[evDate].map((it) => (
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

export default function CalendarCard({ calendar, features }: { calendar: Calendar; features: Record<string, boolean> }) {
  const { data, loading, loadError, loadMonth, shiftMonth, monthLabel, noSuchDay } = calendar;

  return (
    <div className="card">
      <div className="between gap-below">
        <p className="muted flush">
          Public meetings, community events, and facility availability.
        </p>
        <div className="actions">
          <button type="button" className="btn sm" aria-label="Previous month" onClick={() => shiftMonth(-1)}>&larr; Previous</button>
          <strong className="min-xs">{monthLabel}</strong>
          <button type="button" className="btn sm" aria-label="Next month" onClick={() => shiftMonth(1)}>Next &rarr;</button>
        </div>
      </div>

      {noSuchDay && <NotFoundNote what="day" hint="Choose a day in the calendar." />}
      {/* Stays put while a month loads: redrawn, its coloured chips would look like new messages. */}
      <CalendarLegend showReservations={features.reservations !== false} />

      {loading ? (
        <LoadingSkeleton variant="table" label="Loading calendar…" />
      ) : loadError ? (
        <LoadError what="The calendar" message={loadError} onRetry={loadMonth} />
      ) : (
        <>
          <MonthGrid calendar={calendar} />
          <DayDetails calendar={calendar} />
        </>
      )}

      <MonthEvents items={data.items} />
    </div>
  );
}
