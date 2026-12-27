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
import { hasPayableFee, shownFee } from '../../../core/money.js';
import { inWords } from '../../../core/words.js';

/** The fee of a reservation or registration that was looked up, and whether it is paid. */
export default function LookupFee({ of }: { of: { payment_status?: string; fee_amount?: string | null } }) {
  return (
    <p>
      Fee: {of.payment_status === 'waived' && !hasPayableFee(of.fee_amount)
        ? 'none' : `${shownFee(of.fee_amount) || '$0.00'}, ${inWords('payment_status', of.payment_status)}`}
    </p>
  );
}
