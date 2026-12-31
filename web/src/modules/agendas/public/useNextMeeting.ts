/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useEffect, useState } from 'react';
import { notNeeded } from '../../../core/notNeeded.js';
import { publicFetch } from '../../../core/publicFetch.js';
import { todayIso } from '../../../core/api.js';
import type { PublicCalendarOut } from '../../../core/apiTypes/index.js';

export interface CalendarMeeting {
  title: string;
  event_date: string;
  start_time: string;
}

interface CalendarLine extends CalendarMeeting {
  kind: string;
  category: string;
}

const MONTHS_AHEAD = 3;

/**
 * The next meeting on the city calendar, which staff may have entered there before its agenda is published.
 * Null while there is none, or the calendar is off.
 */
export function useNextMeeting() {
  const [meeting, setMeeting] = useState<CalendarMeeting | null>(null);
  useEffect(() => {
    let gone = false;
    const today = todayIso();
    (async () => {
      const [year, month] = today.split('-').map(Number);
      for (let ahead = 0; ahead < MONTHS_AHEAD && !gone; ahead += 1) {
        const first = new Date(year, month - 1 + ahead, 1);
        const name = `${first.getFullYear()}-${String(first.getMonth() + 1).padStart(2, '0')}`;
        const data = await publicFetch<PublicCalendarOut>(`/api/calendar/public?month=${name}`);
        const found = ((data.items || []) as CalendarLine[]).find(
          (i) => i.event_date >= today && /meeting/i.test(`${i.kind} ${i.category}`),
        );
        if (found) {
          if (!gone) setMeeting(found);
          return;
        }
      }
    })().catch(notNeeded('the published agendas still answer when the calendar is off'));
    return () => { gone = true; };
  }, []);
  return meeting;
}
