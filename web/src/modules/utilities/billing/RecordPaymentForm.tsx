/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { api } from '../../../core/api.js';
import { remainingCents } from '../../../core/billPayments.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { withTold } from '../../../core/mailStatus.js';
import { centsToAmount } from '../../../core/money.js';
import RequiredMark from '../../../core/RequiredMark.jsx';
import { useToast } from '../../../core/toast.jsx';
import { refreshStatements } from './useBatchSending.js';
import type { Ref } from 'react';
import type { UtilityBill } from '../types.js';
import WordOptions from '../../../core/WordOptions.jsx';
import { PAID_BY } from '../../../core/words.js';
import type { BillOut } from '../../../core/apiTypes/index.js';

export default function RecordPaymentForm({ bill, method, headingRef, onRecorded, onCancel }: {
  bill: UtilityBill;
  /** How it is paid, unless staff choose another way. */
  method: string;
  headingRef: Ref<HTMLHeadingElement>;
  onRecorded: (method: string) => void;
  onCancel: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: { payment_amount: centsToAmount(remainingCents(bill)), payment_method: method, payment_ref: '' },
    send: ({ payment_amount, ...payment }) => api<BillOut>(`/api/payments/bills/${bill.id}/record-payment`, {
      method: 'POST',
      body: { payment_amount: payment_amount.trim(), ...payment },
    }),
    done: async (saved, { payment_method }) => {
      showToast(withTold(`Recorded payment on ${bill.reference_number}`, saved), 'ok');
      onRecorded(payment_method);
      await refreshStatements();
    },
  });
  return (
    <Form of={form} className="card stack box-info">
      <h2 ref={headingRef} tabIndex={-1} className="card-title">Record Payment — {bill.reference_number} ({bill.account_number})</h2>
      <div className="card-grid">
        <label className="field"><span>Amount ($)<RequiredMark /></span><input required maxLength={32} {...form.register('payment_amount')} /></label>
        <label className="field">
          <span>Method</span>
          <select {...form.register('payment_method')}>
            <WordOptions kind="payment_method" only={PAID_BY} />
          </select>
        </label>
        <label className="field"><span>Check / Reference #</span><input maxLength={128} {...form.register('payment_ref')} /></label>
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Saving…' : 'Confirm Payment'}
        </BusyButton>
        <button type="button" className="btn" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </Form>
  );
}
