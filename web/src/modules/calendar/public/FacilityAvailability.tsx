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
import { formatTime12h, todayIso } from '../../../core/api.js';
import { WEEKDAYS } from './labels.js';
import type { useCalendarData } from './useCalendarData.js';
import type { BookedSlot, Facility } from '../types.js';

/** What is already taken on one day: '' when it is open, or the words to show and read out. */
function takenText(slots: BookedSlot[], hourly: boolean) {
  if (!slots.length) return '';
  if (!hourly || slots.some((b) => (b.rental_mode || 'full_day') === 'full_day' || !b.start_time || !b.end_time)) {
    return slots.every((b) => b.pending) ? 'Pending' : 'Booked';
  }
  return `Taken ${slots.map((b) => `${formatTime12h(b.start_time)}–${formatTime12h(b.end_time)}${b.pending ? ' (pending)' : ''}`).join(', ')}`;
}

function Day({ iso, dayNum, taken, past, selected, onPick }: {
  iso: string; dayNum: number; taken: string; past: boolean; selected: boolean; onPick: (iso: string) => void;
}) {
  const full = taken === 'Booked' || taken === 'Pending';
  const state = past ? 'Past' : taken || 'Open';
  const className = `day${full || past ? ' closed' : taken ? ' part' : ''}`;
  if (full || past) {
    return <td><div className={className}><strong>{dayNum}</strong><span className={past ? 'sr-only' : undefined}>{state}</span></div></td>;
  }
  return (
    <td>
      <button type="button" className={className} aria-pressed={selected} onClick={() => onPick(iso)}>
        <strong>{dayNum}</strong><span>{state}</span>
      </button>
    </td>
  );
}

/** One facility's month, with the days that can still be asked for. Choosing one fills in the date. */
export default function FacilityAvailability({ calendar, facility }: { calendar: ReturnType<typeof useCalendarData>; facility: Facility | null }) {
  const { month, monthLabel, weeks, shiftMonth, data, evDate, setEvDate, loading, loadError } = calendar;
  if (!facility || loadError || (loading && !data.facilities.length)) return null;
  const today = todayIso();
  const byDay: Record<string, BookedSlot[]> = {};
  for (const b of data.booked_slots || []) {
    if (String(b.facility_id) === String(facility.id)) (byDay[b.event_date] ||= []).push(b);
  }
  const atStart = month <= today.slice(0, 7);

  return (
    <div className="availability">
      <div className="cluster-between">
        <button type="button" className="btn sm" aria-label="Previous month" aria-disabled={atStart || undefined} onClick={() => { if (!atStart) shiftMonth(-1); }}>&larr; Previous</button>
        <strong role="status">{monthLabel}</strong>
        <button type="button" className="btn sm" aria-label="Next month" onClick={() => shiftMonth(1)}>Next &rarr;</button>
      </div>
      <div role="region" aria-label={`Open and booked days, ${monthLabel}`} tabIndex={0} className="scroll-x">
        <table>
          <caption>Choose an open day. A pending day is held for a request that staff have not answered yet.</caption>
          <thead>
            <tr>{WEEKDAYS.map((d) => <th key={d} scope="col"><span aria-hidden="true">{d.slice(0, 3)}</span><span className="sr-only">{d}</span></th>)}</tr>
          </thead>
          <tbody>
            {weeks.map((week, w) => (
              <tr key={`${month}-w${w}`}>
                {week.map((dayNum, i) => {
                  if (!dayNum) return <td key={`pad-${i}`} />;
                  const iso = `${month}-${String(dayNum).padStart(2, '0')}`;
                  return (
                    <Day
                      key={iso} iso={iso} dayNum={dayNum} past={iso < today} selected={evDate === iso} onPick={setEvDate}
                      taken={takenText(byDay[iso] || [], Boolean((facility.hourly_fee || '').trim()))}
                    />
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
