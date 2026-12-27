/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { feeCents, formatCents } from '../../../core/money.js';
import { counted } from '../../../core/words.js';
import { counted } from '../../../core/useResultAnnouncement.js';
import type { Facility } from '../types.js';

const minutes = (time: string) => {
  const [h, m] = time.split(':').map(Number);
  return h * 60 + m;
};

/**
 * The server's `compute_reservation_fee`, for showing the total before the request is sent.
 * Both are tested against tests/fixtures/rental_prices.json.
 */
export function rentalPrice(f: Pick<Facility, 'daily_fee' | 'hourly_fee' | 'deposit_amount'>, mode: string, start: string, end: string) {
  const day = feeCents(f.daily_fee);
  const deposit = feeCents(f.deposit_amount);
  let base = day;
  let detail = '';
  if (mode === 'hourly') {
    const rate = feeCents(f.hourly_fee);
    const length = start && end ? minutes(end) - minutes(start) : 0;
    if (length <= 0) return null;
    base = Math.round((rate * length) / 60);
    const [hours, rest] = [Math.floor(length / 60), length % 60];
    detail = [hours && counted(hours, 'hour'), rest && counted(rest, 'minute')].filter(Boolean).join(' ');
    if (day && base > day) {
      base = day;
      detail = 'the full-day price, which is less than these hours at the hourly rate';
    }
  }
  if (deposit) detail = [detail, `includes the ${formatCents(deposit)} deposit`].filter(Boolean).join('; ');
  return { total: base + deposit ? formatCents(base + deposit) : 'Free', detail };
}
