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
import BusyButton from '../../core/BusyButton.jsx';
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import { OPEN_BILL_STATUSES, amountToCents, centsToAmount, remainingCents, billDocumentTitle, billPdfLabel } from '../../core/billPayments.js';
import { buildItemPaymentUrl } from '../../core/paymentUrl.js';
import type { UserPayload } from '../../core/types.js';
import type { PublicBill } from './types.js';

/** What can be done with any bill of the table. */
export interface BillActionsShared {
  me: UserPayload | null;
  canContest: boolean;
  paymentsEnabled: boolean;
  externalPaymentUrl: string;
  payingId: number | null;
  onPay: (bill: PublicBill) => void;
  onContest: (bill: PublicBill) => void;
}

/** The PDF, payment and contest controls of one bill. `verify` is the detail that opens it again. */
export default function BillActions({
  bill: b, verify, me, canContest, paymentsEnabled, externalPaymentUrl, payingId, onPay, onContest,
}: BillActionsShared & { bill: PublicBill; verify: string }) {
  const proofQuery = verify ? `?verify=${encodeURIComponent(verify)}` : '';
  return (
    <div className="actions">
      <a className="btn sm" aria-label={billPdfLabel(b.payment_status, b.reference_number)} href={`/api/payments/public/bills/${encodeURIComponent(b.reference_number)}/receipt.pdf${proofQuery}`} target="_blank" rel="noreferrer">
        PDF
      <span className="sr-only"> (opens in new tab)</span></a>
      <RequestAccessibleVersionButton me={me} documentTitle={billDocumentTitle(b.payment_status, b.reference_number)} documentUrl={`/pay?ref=${encodeURIComponent(b.reference_number)}`} />
      {OPEN_BILL_STATUSES.includes(b.payment_status) && (
        <>
          {paymentsEnabled ? (
            <BusyButton
              className="btn sm primary"
              aria-label={payingId === b.id ? `Redirecting to pay bill ${b.reference_number}` : `Pay Online for bill ${b.reference_number}`}
              busy={payingId === b.id}
              onClick={() => onPay(b)}
            >
              {payingId === b.id ? 'Redirecting…' : 'Pay Online'}
            </BusyButton>
          ) : externalPaymentUrl ? (
            <a
              className="btn sm primary"
              aria-label={`Pay Online for bill ${b.reference_number} (opens in new tab)`}
              href={buildItemPaymentUrl(externalPaymentUrl, amountToCents(b.amount_paid) ? { ...b, amount_due: centsToAmount(remainingCents(b)) } : b)}
              target="_blank"
              rel="noreferrer"
            >
              Pay Online
            <span className="sr-only"> (opens in new tab)</span></a>
          ) : (
            <span className="muted small-text">Pay at City Hall</span>
          )}
          {canContest && b.bill_type === 'citation' && b.payment_status === 'unpaid' && !b.dispute_status && (
            <button
              type="button"
              className="btn sm"
              aria-label={`Contest citation ${b.reference_number}`}
              onClick={() => onContest(b)}
            >
              Contest
            </button>
          )}
        </>
      )}
    </div>
  );
}
