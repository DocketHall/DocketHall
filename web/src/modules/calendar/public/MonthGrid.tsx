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
import { formatTime } from '../../../core/api.js';
import { WEEKDAYS, kindLabel } from './labels.js';
import { isoOf, monthLabel, weeksOf } from './months.js';
import type { CalendarItem } from '../types.js';
import { formatDateOnly } from '../../../core/format.js';
import { counted } from '../../../core/words.js';

function DayCell({ dayNum, weekday, iso, items, selected, onPick }: {
  dayNum: number; weekday: string; iso: string; items: CalendarItem[]; selected: boolean; onPick: (iso: string) => void;
}) {
  return (
    <td className={selected ? 'cal-selected' : undefined} onClick={() => onPick(iso)}>
      <button
        type="button"
        className="cal-day"
        aria-pressed={selected}
        aria-label={`${dayNum} ${weekday} — ${formatDateOnly(iso)}${items.length ? `, ${counted(items.length, 'event')}` : ''}`}
        onClick={(e) => {
          e.stopPropagation();
          onPick(iso);
        }}
      >
        {dayNum}
        <span className="cal-weekday" aria-hidden="true"> {weekday}</span>
      </button>
      {items.length > 0 && (
        <ul>
          {items.map((it) => (
            <li key={it.uid} className={`cal-event cal-${it.kind === 'meeting' || it.kind === 'reservation' ? it.kind : 'event'}`}>
              <strong>{kindLabel(it)}:</strong> <span>{it.title}</span>
              {it.start_time ? ` (${formatTime(it.start_time)}${it.end_time ? `–${formatTime(it.end_time)}` : ''})` : ''}
            </li>
          ))}
        </ul>
      )}
    </td>
  );
}

export default function MonthGrid({ month, items, date, onDate }: {
  month: string; items: CalendarItem[]; date: string; onDate: (iso: string) => void;
}) {
  const byDay: Record<string, CalendarItem[]> = {};
  for (const it of items) (byDay[it.event_date] ||= []).push(it);

  return (
    <div role="region" aria-label="Calendar month" tabIndex={0}>
    <table className="cal-grid">
      <caption className="sr-only">{`Events in ${monthLabel(month)}`}</caption>
      <thead>
        <tr>
          {WEEKDAYS.map((d) => (
            <th key={d} scope="col"><span aria-hidden="true">{d.slice(0, 3)}</span><span className="sr-only">{d}</span></th>
          ))}
        </tr>
      </thead>
      <tbody>
        {weeksOf(month).map((week, w) => (
          <tr key={`${month}-w${w}`}>
            {week.map((dayNum, i) => {
              if (!dayNum) return <td key={`pad-${w}-${i}`} className="cal-pad" />;
              const iso = isoOf(month, dayNum);
              return <DayCell key={iso} dayNum={dayNum} weekday={WEEKDAYS[i]} iso={iso} items={byDay[iso] || []} selected={date === iso} onPick={onDate} />;
            })}
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}
