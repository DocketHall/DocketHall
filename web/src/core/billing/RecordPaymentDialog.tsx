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
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';
import ModalDialog from '../ModalDialog.jsx';
import ModalHeader from '../ModalHeader.jsx';
import RefundFields from './RefundFields.jsx';

export default function RecordPaymentDialog({ payment }: { payment: PaymentState }) {
  const {
    paymentBill, setPaymentBill, paymentMode, payAmount, setPayAmount, payMethod, setPayMethod, payRef,
    setPayRef, recordingPayment, paymentError, submitRecordPayment,
  } = payment;
  return (
    <ModalDialog
      ariaLabelledBy="record-payment-title"
      onClose={() => { if (!recordingPayment) setPaymentBill(null); }}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="record-payment-title" onClose={() => { if (!recordingPayment) setPaymentBill(null); }}>{paymentMode === 'refund' ? 'Record Refund' : 'Record Payment'} — {paymentBill?.reference_number}</ModalHeader>
        <p className="muted flush-top">
          Amount Due: <strong>{paymentBill?.amount_due}</strong>
          {paymentBill?.amount_paid ? ` · Paid: ${paymentBill.amount_paid}` : ''}
        </p>
        <form onSubmit={submitRecordPayment} className="stack">
          <FormError error={paymentError} fields={{ payment_amount: 'pay-modal-amount', refund_amount: 'pay-modal-amount', payment_method: 'pay-modal-method', payment_ref: 'pay-modal-ref', reason: 'pay-modal-reason' }} />
          <div className="field">
            <label htmlFor="pay-modal-amount">{paymentMode === 'refund' ? 'Refund Amount *' : 'Payment Amount *'}</label>
            <input id="pay-modal-amount" required value={payAmount} onChange={(e) => setPayAmount(e.target.value)} placeholder="e.g. 75.00" />
          </div>
          <div className="field">
            <label htmlFor="pay-modal-method">Method</label>
            <select id="pay-modal-method" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
              <option value="check">Check</option>
              <option value="cash">Cash</option>
              <option value="ach">ACH / Bank Transfer</option>
              <option value="card">Card</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="pay-modal-ref">Check # or Receipt Reference (optional)</label>
            <input id="pay-modal-ref" value={payRef} onChange={(e) => setPayRef(e.target.value)} placeholder="e.g. CHK-1042" />
          </div>
          {paymentMode === 'refund' && (payMethod === 'card' || paymentBill?.payment_method === 'stripe') && (
            <p className="error-msg" role="note">
              This only records the refund. No money goes back to the card. To refund a card payment, do it in Stripe (or your card terminal) and choose Card here. If you gave the money back another way, choose how.
            </p>
          )}
          {paymentMode === 'refund' && <RefundFields payment={payment} />}
          {paymentMode !== 'refund' && paymentBill?.payer_email && (
            <p className="field-hint">Saving emails a receipt to {paymentBill.payer_email}, if outgoing email is set up.</p>
          )}
          <div className="actions actions-end gap-above-sm">
            <BusyButton type="button" className="btn" busy={recordingPayment} onClick={() => setPaymentBill(null)}>Cancel</BusyButton>
            <BusyButton type="submit" className="btn primary" busy={recordingPayment}>
              {recordingPayment ? 'Saving…' : (paymentMode === 'refund' ? 'Record Refund' : 'Record Payment')}
            </BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
