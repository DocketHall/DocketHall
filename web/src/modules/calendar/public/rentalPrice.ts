/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { feeCents, formatMoney } from '../../../core/money.js';
import type { Facility } from '../types.js';

const minutes = (time: string) => {
  const [h, m] = time.split(':').map(Number);
  return h * 60 + m;
};

/** The server's `compute_reservation_fee`, for showing the total before the request is sent. */
export function rentalPrice(f: Pick<Facility, 'daily_fee' | 'hourly_fee' | 'deposit_amount'>, mode: string, start: string, end: string) {
  const day = feeCents(f.daily_fee);
  const deposit = feeCents(f.deposit_amount);
  let base = day;
  let detail = '';
  if (mode === 'hourly') {
    const rate = feeCents(f.hourly_fee);
    const length = start && end ? minutes(end) - minutes(start) : 0;
    if (!rate || length <= 0) return null;
    base = Math.round((rate * length) / 60);
    detail = `${length / 60} ${length === 60 ? 'hour' : 'hours'}`;
    if (day && base > day) {
      base = day;
      detail = 'the full-day price, which is less than these hours at the hourly rate';
    }
  }
  if (deposit) detail = [detail, `includes the ${formatMoney(deposit / 100)} deposit`].filter(Boolean).join('; ');
  return { total: base + deposit ? formatMoney((base + deposit) / 100) : 'Free', detail };
}
