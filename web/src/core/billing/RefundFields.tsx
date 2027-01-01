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
import { useWatch } from 'react-hook-form';
import { amountToCents } from '../billPayments.js';
import type { BillRecord } from '../componentTypes.js';
import type { AppForm } from '../form.js';

export const paidCents = (bill: BillRecord) => amountToCents(bill.amount_paid) || amountToCents(bill.amount_due);

export const isFullRefund = (bill: BillRecord, amount: string) => amountToCents(amount) >= paidCents(bill);

interface RefundFieldsProps {
  form: AppForm<{ amount: string; method: string; reference: string; reason: string; cancel_debt: boolean }>;
  bill: BillRecord;
}

export default function RefundFields({ form, bill }: RefundFieldsProps) {
  const [amount, cancelDebt] = useWatch({ control: form.control, name: ['amount', 'cancel_debt'] });
  const full = isFullRefund(bill, amount);
  const waived = bill.payment_status === 'waived';
  return (
    <div className="field">
      <label htmlFor="pay-modal-reason">Refund Reason (optional)</label>
      <input id="pay-modal-reason" {...form.register('reason')} placeholder="e.g. Overpayment / Returned check" />
      {!waived && (
        <label className="check-option gap-above-sm">
          <input type="checkbox" checked={cancelDebt && full} disabled={!full} onChange={(e) => form.set('cancel_debt', e.target.checked)} />
          Also cancel this bill (nothing more is owed)
        </label>
      )}
      <p className="muted subtitle">
        {waived ? 'This bill is waived. The refunded amount is not owed again.' : 'Otherwise the refunded amount is owed again.'}
      </p>
    </div>
  );
}
