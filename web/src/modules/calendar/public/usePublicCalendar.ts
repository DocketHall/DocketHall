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

import { useMemo } from 'react';
import { listOf } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import type { PublicCalendarOut } from '../../../core/apiTypes/index.js';

/** What is on in a month, and the facilities with the times they are taken. `onlyFacility`: for the request page of that one, or of none (null). */
export function usePublicCalendar(month: string, { single, onlyFacility }: { single: boolean; onlyFacility: number | null }) {
  // One facility's answer covers every month, so turning the page there loads nothing.
  const url = single ? '/api/calendar/facilities/public' : `/api/calendar/public?month=${encodeURIComponent(month)}`;
  const { data, loading: first, stale, asking, error, reload } = usePublicApi<PublicCalendarOut>(url, { keep: true });
  const loading = first || (stale && asking);
  return {
    // When a month fails, the facilities stay, so that a request in progress is not lost, but not the events of another month.
    items: listOf(single || (stale && !asking) ? undefined : data?.items),
    slots: listOf(data?.booked_slots),
    boards: listOf(data?.boards),
    facilities: useMemo(() => listOf(data?.facilities).filter((f) => !single || f.id === onlyFacility), [data, single, onlyFacility]),
    loading,
    error: loading ? '' : error,
    reload,
  };
}
