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
import type { AccountData, AccountUser, UnpaidItem } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import { buildItemPaymentUrl } from '../paymentUrl.js';

/** Online checkout, the city's own payment site, or City Hall. */
interface PayItemControlProps {
  item: UnpaidItem;
  data?: AccountData | null;
  user: AccountUser;
  displayName?: string;
  payingKey?: string | null;
  handlePayOnline: (item: UnpaidItem) => void;
}

export default function PayItemControl({ item, data, user, displayName, payingKey, handlePayOnline }: PayItemControlProps) {
  if (data?.stripe_enabled) {
    return (
    <BusyButton
      type="button"
      className="btn sm primary"
      aria-label={payingKey === item.key ? `Redirecting to pay ${item.label}` : `Pay Online for ${item.label}`}
      busy={payingKey === item.key}
      onClick={() => handlePayOnline(item)}
    >
      {payingKey === item.key ? 'Redirecting…' : 'Pay Online'}
    </BusyButton>
    );
  }
  if (data?.external_payment_url) {
    return (
    <a
      className="btn sm primary"
      aria-label={`Pay Online for ${item.label} (opens in new tab)`}
      href={buildItemPaymentUrl(data.external_payment_url, {
        reference_number: item.reference_number || (item.label.split(' ').slice(1).join(' ')),
        fee_amount: item.fee_amount,
        applicant_name: displayName || user.username,
        applicant_email: user.email,
        service_address: item.service_address || '',
      })}
      target="_blank"
      rel="noreferrer"
    >
      Pay Online
    <span className="sr-only"> (opens in new tab)</span></a>
    );
  }
  return <span className="muted small-text">Pay at City Hall</span>;
}
