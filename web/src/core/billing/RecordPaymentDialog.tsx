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
import { api } from '../api.js';
import { remainingCents } from '../billPayments.js';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import type { BillRecord } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import { useAppForm } from '../form.js';
import { refresh } from '../loaded.js';
import { withTold } from '../mailStatus.js';
import ModalDialog from '../ModalDialog.jsx';
import CloseDialogButton from '../CloseDialogButton.jsx';
import ModalHeader from '../ModalHeader.jsx';
import { centsToAmount } from '../money.js';
import RefundFields, { isFullRefund, paidCents } from './RefundFields.jsx';
import { useToast } from '../toast.jsx';
import WordOptions from '../WordOptions.jsx';
import { PAID_BY } from '../words.js';
import type { BillOut } from '../apiTypes/index.js';

/** What the API calls the fields, in a payment and in a refund. */
const FIELD_IDS = {
  payment_amount: 'pay-modal-amount', refund_amount: 'pay-modal-amount',
  payment_method: 'pay-modal-method', refund_method: 'pay-modal-method',
  payment_ref: 'pay-modal-ref', refund_ref: 'pay-modal-ref',
};

interface RecordPaymentDialogProps {
  bill: BillRecord;
  mode: 'payment' | 'refund';
  onClose: () => void;
}

export default function RecordPaymentDialog({ bill, mode, onClose }: RecordPaymentDialogProps) {
  const showToast = useToast();
  const isRefund = mode === 'refund';
  const form = useAppForm({
    values: {
      amount: centsToAmount(isRefund ? paidCents(bill) : remainingCents(bill)), method: 'check', reference: '', reason: '', cancel_debt: false,
    },
    send: ({ amount, method, reference, reason, cancel_debt }) => (isRefund
      ? api<BillOut>(`/api/payments/bills/${bill.id}/refund`, {
        method: 'POST',
        body: {
          refund_amount: amount.trim(), refund_method: method, refund_ref: reference.trim(), reason: reason.trim(),
          ...(cancel_debt && isFullRefund(bill, amount) ? { cancel_debt: true } : {}),
        },
      })
      : api<BillOut>(`/api/payments/bills/${bill.id}/record-payment`, {
        method: 'POST', body: { payment_amount: amount.trim(), payment_method: method, payment_ref: reference.trim() },
      })),
    done: async (saved) => {
      showToast(isRefund ? `Recorded refund on ${bill.reference_number}` : withTold(`Recorded payment on ${bill.reference_number}`, saved), 'ok');
      onClose();
      await refresh('/api/payments');
    },
  });
  const method = useWatch({ control: form.control, name: 'method' });
  return (
    <ModalDialog
      ariaLabelledBy="record-payment-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="record-payment-title">{isRefund ? 'Record Refund' : 'Record Payment'} — {bill.reference_number}</ModalHeader>
        <p className="muted flush-top">
          Amount Due: <strong>{bill.amount_due}</strong>
          {bill.amount_paid ? ` · Paid: ${bill.amount_paid}` : ''}
        </p>
        <Form of={form} fields={FIELD_IDS} className="stack">
          <Field label={isRefund ? 'Refund Amount' : 'Payment Amount'} required>
            <input id="pay-modal-amount" {...form.register('amount')} placeholder="e.g. 75.00" />
          </Field>
          <div className="field">
            <label htmlFor="pay-modal-method">Method</label>
            <select id="pay-modal-method" {...form.register('method')}>
              <WordOptions kind="payment_method" only={PAID_BY} />
            </select>
          </div>
          <div className="field">
            <label htmlFor="pay-modal-ref">Check # or Receipt Reference (optional)</label>
            <input id="pay-modal-ref" {...form.register('reference')} placeholder="e.g. CHK-1042" />
          </div>
          {isRefund && (method === 'card' || bill.payment_method === 'stripe') && (
            <p className="error-msg" role="note">
              This only records the refund. No money goes back to the card. To refund a card payment, do it in Stripe (or your card terminal) and choose Card here. If you gave the money back another way, choose how.
            </p>
          )}
          {isRefund && <RefundFields form={form} bill={bill} />}
          {!isRefund && bill.payer_email && (
            <p className="field-hint">Saving emails a receipt to {bill.payer_email}, if outgoing email is set up.</p>
          )}
          <div className="actions actions-end gap-above-sm">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Saving…' : (isRefund ? 'Record Refund' : 'Record Payment')}
            </BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
