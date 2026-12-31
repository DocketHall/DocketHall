/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { usePublicApi } from '../../../core/usePublicApi.js';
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

/** The first meeting from today on in a month such as "2026-03", and whether that month is known to have none. */
function useMeetingIn(month: string | null) {
  const { data } = usePublicApi<PublicCalendarOut>(month ? `/api/calendar/public?month=${month}` : null);
  const today = todayIso();
  const found = ((data?.items || []) as CalendarLine[]).find((i) => i.event_date >= today && /meeting/i.test(`${i.kind} ${i.category}`));
  return { found, none: Boolean(data && !found) };
}

function monthName(ahead: number) {
  const [year, month] = todayIso().split('-').map(Number);
  const first = new Date(year, month - 1 + ahead, 1);
  return `${first.getFullYear()}-${String(first.getMonth() + 1).padStart(2, '0')}`;
}

/**
 * The next meeting on the city calendar, which staff may have entered there before its agenda is published.
 * Looks three months ahead, a month at a time. Null while there is none, or the calendar is off.
 */
export function useNextMeeting(): CalendarMeeting | null {
  const now = useMeetingIn(monthName(0));
  const next = useMeetingIn(now.none ? monthName(1) : null);
  const last = useMeetingIn(next.none ? monthName(2) : null);
  return now.found ?? next.found ?? last.found ?? null;
}
