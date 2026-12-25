/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { formatDateOnly } from '../../core/api.js';

export const facilityPrice = (f) => [
  `${f.daily_fee || 'Free'} per day`,
  f.hourly_fee ? `${f.hourly_fee} per hour` : '',
  f.deposit_amount ? `${f.deposit_amount} deposit` : '',
].filter(Boolean).join(' · ');
export const programPrice = (p) => [p.fee_amount, p.start_date ? `Starts ${formatDateOnly(p.start_date)}` : ''].filter(Boolean).join(' · ');
