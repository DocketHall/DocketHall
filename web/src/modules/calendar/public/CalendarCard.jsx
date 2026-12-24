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
import { formatDateOnly, formatTime12h } from '../../../core/api.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import MonthGrid from './MonthGrid.jsx';
import { kindLabel } from './labels.js';

function CalendarLegend({ showReservations }) {
  return (
    <div className="u-display-flex u-wrap-wrap u-gap-75 u-mb-75 u-fs-80 u-text-slate-700" aria-label="Calendar legend">
      <span className="u-display-inline-flex u-items-center u-gap-25 u-p-2px-p5rem u-bg-blue-50 u-text-blue-700 u-border-1px-solid-blue-200 u-fw-600">Mtg: Meeting</span>
      {showReservations && (
        <span className="u-display-inline-flex u-items-center u-gap-25 u-p-2px-p5rem u-bg-red-50 u-text-red-800 u-border-1px-solid-red-200 u-fw-600">Booked: Reservation</span>
      )}
      <span className="u-display-inline-flex u-items-center u-gap-25 u-p-2px-p5rem u-bg-emerald-50 u-text-emerald-800 u-border-1px-solid-emerald-200 u-fw-600">Event: City Event</span>
    </div>
  );
}

function DayDetails({ calendar }) {
  const { month, evDate, itemsByDay } = calendar;

  return (
    <>
      {evDate && evDate.startsWith(month) && (
        <section aria-labelledby="cal-day-heading" className="u-mt-75">
          <h2 id="cal-day-heading" className="u-m-0-0-p25rem u-fs-100">
            {new Date(`${evDate}T00:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}
          </h2>
          {(itemsByDay[evDate] || []).length === 0 ? (
            <p className="muted u-m-0">Nothing is scheduled on this day.</p>
          ) : (
            <ul className="u-m-0 u-pl-125">
              {itemsByDay[evDate].map((it) => (
                <li key={it.uid}>
                  <strong>{kindLabel(it)}:</strong> {it.title}
                  {it.category ? ` — ${it.category}` : ''}
                  {it.start_time ? `, ${formatTime12h(it.start_time)}` : ''}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}

function MonthEvents({ items }) {
  return (
    <>
      {(items || []).filter((it) => it.kind === 'meeting' || it.kind === 'event').length > 0 && (
        <div className="u-mt-100 u-pt-75 u-border-top-1px-solid-slate-200">
          <h2 className="u-fs-100 u-m-0-0-p5rem">
            Meetings &amp; City Events This Month
          </h2>
          <div className="u-display-flex u-dir-column u-gap-25">
            {(items || [])
              .filter((it) => it.kind === 'meeting' || it.kind === 'event')
              .map((it) => {
                const rawId = String(it.uid || '').split('-')[1];
                return (
                  <div key={it.uid} className="between u-fs-85 u-p-p25rem-p5rem u-bg-slate-50 u-radius-6px u-gap-50">
                    <div>
                      <strong>{formatDateOnly(it.event_date)}</strong>
                      {it.start_time ? ` · ${formatTime12h(it.start_time)}` : ''} — {it.title}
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

export default function CalendarCard({ calendar, features }) {
  const { data, loading, loadError, loadMonth, shiftMonth, monthLabel } = calendar;

  return (
    <div className="card">
      <div className="between u-mb-100 u-wrap-wrap u-gap-75">
        <p className="muted u-m-0">
          Public meetings, community events, and facility availability.
        </p>
        <div className="actions">
          <button type="button" className="btn sm" aria-label="Previous month" onClick={() => shiftMonth(-1)}>&larr; Previous</button>
          <strong className="u-minw-140px u-text-align-center">{monthLabel}</strong>
          <button type="button" className="btn sm" aria-label="Next month" onClick={() => shiftMonth(1)}>Next &rarr;</button>
        </div>
      </div>

      {loading ? (
        <LoadingSkeleton variant="table" label="Loading calendar…" />
      ) : loadError ? (
        <div role="alert" className="error-msg u-m-0">
          The calendar could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadMonth}>Try Again</button>
        </div>
      ) : (
        <>
          <CalendarLegend showReservations={features.reservations !== false} />
          <MonthGrid calendar={calendar} />
          <DayDetails calendar={calendar} />
        </>
      )}

      <MonthEvents items={data.items} />
    </div>
  );
}
