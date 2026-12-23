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
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.65rem', marginBottom: '.65rem', fontSize: '.78rem', color: 'var(--cd-slate-700)' }} aria-label="Calendar legend">
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', padding: '2px 7px', borderRadius: 4, background: 'var(--cd-blue-50)', color: 'var(--cd-blue-700)', border: '1px solid var(--cd-blue-200)', fontWeight: 600 }}>Mtg: Meeting</span>
      {showReservations && (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', padding: '2px 7px', borderRadius: 4, background: 'var(--cd-red-50)', color: 'var(--cd-red-800)', border: '1px solid var(--cd-red-200)', fontWeight: 600 }}>Booked: Reservation</span>
      )}
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', padding: '2px 7px', borderRadius: 4, background: 'var(--cd-emerald-50)', color: 'var(--cd-emerald-800)', border: '1px solid var(--cd-emerald-200)', fontWeight: 600 }}>Event: City Event</span>
    </div>
  );
}

function DayDetails({ calendar }) {
  const { month, evDate, itemsByDay } = calendar;

  return (
    <>
      {evDate && evDate.startsWith(month) && (
        <section aria-labelledby="cal-day-heading" style={{ marginTop: '.85rem' }}>
          <h2 id="cal-day-heading" style={{ margin: '0 0 .35rem', fontSize: '1rem' }}>
            {new Date(`${evDate}T00:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}
          </h2>
          {(itemsByDay[evDate] || []).length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>Nothing is scheduled on this day.</p>
          ) : (
            <ul style={{ margin: 0, paddingLeft: '1.2rem' }}>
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
        <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid var(--cd-slate-200)' }}>
          <h2 style={{ fontSize: '1rem', margin: '0 0 .45rem' }}>
            Meetings &amp; City Events This Month
          </h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
            {(items || [])
              .filter((it) => it.kind === 'meeting' || it.kind === 'event')
              .map((it) => {
                const rawId = String(it.uid || '').split('-')[1];
                return (
                  <div key={it.uid} className="between" style={{ fontSize: '.86rem', padding: '.3rem .5rem', background: 'var(--cd-slate-50)', borderRadius: 6, gap: '.5rem' }}>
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
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.75rem' }}>
        <p className="muted" style={{ margin: 0 }}>
          Public meetings, community events, and facility availability.
        </p>
        <div className="actions">
          <button type="button" className="btn sm" aria-label="Previous month" onClick={() => shiftMonth(-1)}>&larr; Previous</button>
          <strong style={{ minWidth: 140, textAlign: 'center' }}>{monthLabel}</strong>
          <button type="button" className="btn sm" aria-label="Next month" onClick={() => shiftMonth(1)}>Next &rarr;</button>
        </div>
      </div>

      {loading ? (
        <LoadingSkeleton variant="table" label="Loading calendar…" />
      ) : loadError ? (
        <div role="alert" className="error-msg" style={{ margin: 0 }}>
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
