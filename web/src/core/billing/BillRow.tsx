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
import Tag from '../Tag.jsx';
import type { BillRecord } from '../componentTypes.js';
import ActionMenu from '../ActionMenu.jsx';
import StatusBadge from '../StatusBadge.jsx';
import { formatDateOnly } from '../api.js';
import { OPEN_BILL_STATUSES, amountToCents, billPdfLabel, takesPayment } from '../billPayments.js';
import { inWords } from '../words.js';

interface BillRowProps {
  bill: BillRecord;
  onRecordPayment: (bill: BillRecord, mode: 'payment' | 'refund') => void;
  onSetStatus: (bill: BillRecord, status: string) => void;
  onReopen: (bill: BillRecord) => void;
  onDelete: (bill: BillRecord) => void;
  onBillAgain?: (bill: BillRecord) => void;
}

export default function BillRow({ bill: b, onRecordPayment: handleRecordPayment, onSetStatus: handleSetStatus, onReopen: handleReopen, onDelete: handleDelete, onBillAgain }: BillRowProps) {
  return (
  <tr>
    <td>
      <strong>{b.reference_number}</strong>
      {b.late_fee_applied && <div><Tag tone="warn">Late Fee</Tag></div>}
      {b.dispute_status === 'contested' && <div><Tag tone="warn">Contested</Tag></div>}
    </td>
    <td>
      <div>{inWords('bill_type', b.bill_type)}</div>
      {b.account_number && <div className="muted small-text">Acct: {b.account_number}</div>}
      {b.gl_account_code && <div className="muted small-text">GL: <code>{b.gl_account_code}</code></div>}
    </td>
    <td>
      <div>{b.payer_name || '—'}</div>
      <div className="muted small-text">{b.service_address || b.payer_email || ''}</div>
    </td>
    <td>{b.description || '—'}</td>
    <td>
      <strong>{b.amount_due}</strong>
      {b.amount_paid && <div className="muted small-text">Paid: {b.amount_paid}</div>}
    </td>
    <td>{formatDateOnly(b.due_date, '—')}</td>
    <td>
      <StatusBadge kind="bill_status" status={b.payment_status} />
    </td>
    <td>
      <div className="actions">
        {!OPEN_BILL_STATUSES.includes(b.payment_status) && (
          <a className="btn sm" aria-label={billPdfLabel(b.payment_status, b.reference_number)} href={`/api/payments/bills/${b.id}/receipt.pdf`} target="_blank" rel="noreferrer">
            PDF
            <span className="sr-only"> (opens in new tab)</span>
          </a>
        )}
        {takesPayment(b) && (
          <button type="button" className="btn sm" aria-label={`Record Payment for bill ${b.reference_number}`} onClick={() => handleRecordPayment(b, 'payment')}>
            Record Payment
          </button>
        )}
        <ActionMenu
          label={`More actions for bill ${b.reference_number}`}
          items={[
            { label: 'PDF', ariaLabel: billPdfLabel(b.payment_status, b.reference_number), href: `/api/payments/bills/${b.id}/receipt.pdf`, target: '_blank', rel: 'noreferrer', hidden: !OPEN_BILL_STATUSES.includes(b.payment_status) },
            { label: 'Mark Paid', hidden: !OPEN_BILL_STATUSES.includes(b.payment_status), onClick: () => handleSetStatus(b, 'paid') },
            { label: 'Refund', hidden: !['paid', 'partial'].includes(b.payment_status) && !(b.payment_status === 'waived' && amountToCents(b.amount_paid)), onClick: () => handleRecordPayment(b, 'refund') },
            { label: 'Waive', hidden: b.payment_status !== 'unpaid', onClick: () => handleSetStatus(b, 'waived') },
            { label: 'Reopen', hidden: !['paid', 'waived', 'refunded'].includes(b.payment_status), onClick: () => handleReopen(b) },
            { label: 'New Bill for This Payer', hidden: !onBillAgain, onClick: () => onBillAgain?.(b) },
            { label: 'Delete', danger: true, hidden: b.payment_status !== 'unpaid' || Boolean(b.amount_paid), onClick: () => handleDelete(b) },
          ]}
        />
      </div>
    </td>
  </tr>
  );
}
