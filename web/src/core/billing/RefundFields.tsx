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
import type { PaymentState } from '../componentTypes.js';

export default function RefundFields({ payment }: { payment: PaymentState }) {
  const { refundReason, setRefundReason, cancelDebt, setCancelDebt, isFullRefund, paymentBill } = payment;
  const waived = paymentBill?.payment_status === 'waived';
  return (
    <div className="field">
      <label htmlFor="pay-modal-reason">Refund Reason (optional)</label>
      <input id="pay-modal-reason" value={refundReason} onChange={(e) => setRefundReason(e.target.value)} placeholder="e.g. Overpayment / Returned check" />
      {!waived && (
        <label className="check-option gap-above-sm">
          <input type="checkbox" checked={cancelDebt && isFullRefund} disabled={!isFullRefund} onChange={(e) => setCancelDebt(e.target.checked)} />
          Also cancel this bill (nothing more is owed)
        </label>
      )}
      <p className="muted subtitle">
        {waived ? 'This bill is waived. The refunded amount is not owed again.' : 'Otherwise the refunded amount is owed again.'}
      </p>
    </div>
  );
}
