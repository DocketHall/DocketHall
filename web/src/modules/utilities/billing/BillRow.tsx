/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { formatDateOnly } from '../../../core/api.js';
import Tag from '../../../core/Tag.jsx';
import { OPEN_BILL_STATUSES, remainingCents, billPdfLabel } from '../../../core/billPayments.js';
import { centsToAmount } from '../../../core/money.js';
import RowActions from '../../../core/RowActions.jsx';
import type { UtilityBill } from '../types.js';
import { inWords } from '../../../core/words.js';

export default function BillRow({ b, stripeEnabled, setPaymentBill, setPayAmount, handlePayOnline, handleEmailBill }: {
  b: UtilityBill;
  stripeEnabled: boolean;
  setPaymentBill: (bill: UtilityBill) => void;
  setPayAmount: (amount: string) => void;
  handlePayOnline: (bill: UtilityBill) => void;
  handleEmailBill: (bill: UtilityBill) => void;
}) {
  return (
    <tr key={b.id}>
      <td>{b.reference_number}</td>
      <td><strong>{b.account_number}</strong></td>
      <td>{b.payer_name || '—'}</td>
      <td>{b.service_address || '—'}</td>
      <td>{formatDateOnly(b.due_date, '—')}</td>
      <td>
        <strong>{b.amount_due}</strong>
        {b.amount_paid && <div className="muted small-text">Paid: {b.amount_paid}</div>}
      </td>
      <td>{/* A status with no label of its own is shown as it is. */}
        {inWords('bill_status', b.payment_status)}</td>
      <td>
        {b.mail_status ? (
          <Tag tone={b.mail_status === 'delivered' ? 'ok' : (['failed', 'returned', 'canceled'].includes(b.mail_status) ? 'danger' : 'info')}>
            {b.mail_status}
          </Tag>
        ) : '—'}
      </td>
      <td>
        <RowActions label={`More actions for bill ${b.reference_number}`}>
        {OPEN_BILL_STATUSES.includes(b.payment_status) && (
          <>
            <button
              type="button"
              className="btn sm primary"
              aria-label={`Record Payment for bill ${b.reference_number}`}
              onClick={() => {
                setPaymentBill(b);
                setPayAmount(centsToAmount(remainingCents(b)));
              }}
            >
              Record Payment
            </button>
            {stripeEnabled && (
              <button
                type="button"
                className="btn sm"
                aria-label={`Pay Online for bill ${b.reference_number}`}
                onClick={() => handlePayOnline(b)}
              >
                Pay Online
              </button>
            )}
            {b.notice_held && b.payer_email && (
              <button
                type="button"
                className="btn sm"
                aria-label={`Email Resident for bill ${b.reference_number}`}
                onClick={() => handleEmailBill(b)}
              >
                Email Resident
              </button>
            )}
          </>
        )}
        <a
          className="btn sm"
          aria-label={billPdfLabel(b.payment_status, b.reference_number)}
          href={`/api/payments/bills/${b.id}/receipt.pdf`}
          target="_blank"
          rel="noreferrer"
        >
          PDF
        <span className="sr-only"> (opens in new tab)</span></a>
      </RowActions>
    </td>
    </tr>
  );
}
