/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useSettled } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import type { RentalPriceOut } from '../../../core/apiTypes/index.js';

const WAIT_MS = 300;

/** What the request costs with these hours, worked out by the server as when it is sent. Null until the hours make sense. */
export function useRentalPrice(facilityId: number, { hourly, start, end }: { hourly: boolean; start: string; end: string }): RentalPriceOut | null {
  const hours = hourly ? `rental_mode=hourly&start_time=${encodeURIComponent(start)}&end_time=${encodeURIComponent(end)}` : 'rental_mode=full_day';
  const complete = !hourly || (start && end && start < end);
  const url = complete ? `/api/calendar/facilities/public/${facilityId}/price?${hours}` : null;
  const settled = useSettled(url, WAIT_MS);
  // Without an answer the rates stay on the page, and the fee is worked out when the request is sent.
  const { data } = usePublicApi<RentalPriceOut>(url === settled ? url : null);
  return data ?? null;
}
