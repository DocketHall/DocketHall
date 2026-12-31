/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { dayPrice, feeText } from '../../core/money.js';
import { formatDateOnly } from '../../core/api.js';
import type { RentedFacility, RentedProgram } from './types.js';

export const facilityPrice = (f: RentedFacility) => [
  dayPrice(f.daily_fee, ' per day'),
  f.hourly_fee ? `${f.hourly_fee} per hour` : '',
  f.deposit_amount ? `${f.deposit_amount} deposit` : '',
].filter(Boolean).join(' · ');
export const programPrice = (p: RentedProgram) => [feeText(p.fee_amount), p.start_date ? `Starts ${formatDateOnly(p.start_date)}` : ''].filter(Boolean).join(' · ');
