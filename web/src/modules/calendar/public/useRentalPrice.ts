/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useEffect, useState } from 'react';
import { notNeeded } from '../../../core/notNeeded.js';
import { publicFetch } from '../../../core/publicFetch.js';

const WAIT_MS = 300;

export interface RentalPrice { total_cents: number; total_text: string; detail: string }

/** What the request costs with these hours, worked out by the server as when it is sent. Null until the hours make sense. */
export function useRentalPrice(facilityId: number | undefined, mode: string, start: string, end: string): RentalPrice | null {
  const hours = mode === 'hourly' ? `&start_time=${encodeURIComponent(start)}&end_time=${encodeURIComponent(end)}` : '';
  const complete = mode !== 'hourly' || (start && end && start < end);
  const url = facilityId && complete ? `/api/calendar/facilities/public/${facilityId}/price?rental_mode=${mode}${hours}` : '';
  const [priced, setPriced] = useState<{ url: string; price: RentalPrice | null }>({ url: '', price: null });

  useEffect(() => {
    if (!url) return undefined;
    let current = true;
    const timer = setTimeout(() => {
      publicFetch(url)
        .then((price) => { if (current) setPriced({ url, price }); })
        .catch(notNeeded('the rates stay on the page, and the fee is worked out when the request is sent'));
    }, WAIT_MS);
    return () => { current = false; clearTimeout(timer); };
  }, [url]);

  return url && priced.url === url ? priced.price : null;
}
