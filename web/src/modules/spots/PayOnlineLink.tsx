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
import { formatCents } from './SpotDiagram.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import type { PublicSpotOrder } from './types.js';

/** How to pay online, on the city's payment page with this order already filled in. */
export default function PayOnlineLink({ order }: { order: Pick<PublicSpotOrder, 'payment_url' | 'total_cents' | 'emails_payment_link'> }) {
  const href = safeHttpUrl(order.payment_url);
  if (!href) return null;
  return (
    <div>
      <h4>Pay online now</h4>
      <p>The amount, your name, address and reference number are filled in for you.</p>
      <p>
        <a className="btn primary" href={href} target="_blank" rel="noreferrer">
          Pay {formatCents(order.total_cents)} Online<span className="sr-only"> (opens in new tab)</span>
        </a>
      </p>
      {order.emails_payment_link && <p>We also emailed you this link, so you can pay later.</p>}
    </div>
  );
}
