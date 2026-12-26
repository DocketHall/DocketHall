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

import React, { useEffect, useEffectEvent, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { FEE_CATEGORY_LABELS, paymentMessage } from './feeLedgerFormat.js';
import type { PermitDetail } from '../detailTypes.js';

/** Adds one fee, payment, refund, escrow movement or waiver to the ledger. */
export default function FeeEntryForm({ permit, paymentAsked = 0, busy, setBusy, onUpdated }: {
  permit: PermitDetail; paymentAsked?: number; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const [entryError, setEntryError] = useState<unknown>(null);
  const [feeType, setFeeType] = useState('fee');
  const [feeCategory, setFeeCategory] = useState('consultant');
  const [feeDesc, setFeeDesc] = useState('');
  const [feeAmt, setFeeAmt] = useState('');
  const [feeMethod, setFeeMethod] = useState('');
  const [feeRef, setFeeRef] = useState('');
  const showToast = useToast();
  const amountRef = useRef<HTMLInputElement>(null);

  /** What is still owed toward the chosen kind of payment, ready to be changed. */
  function chooseType(type: string) {
    setFeeType(type);
    const owed = { payment: permit.fee_summary?.balance_due_cents, escrow_deposit: permit.fee_summary?.escrow_due_cents }[type];
    setFeeAmt(Number(owed || 0) > 0 ? (Number(owed) / 100).toFixed(2) : '');
  }

  const choosePayment = useEffectEvent(() => chooseType('payment'));
  useEffect(() => {
    if (!paymentAsked) return;
    choosePayment();
    amountRef.current?.focus();
  }, [paymentAsked]);

  return (
    <form
      className="row entry-form"
      onSubmit={async (e) => {
        e.preventDefault();
        setEntryError(null);
        const amt = parseFloat(feeAmt);
        if (!feeDesc.trim() || Number.isNaN(amt) || amt <= 0) return;
        setBusy(true);
        try {
          const updated = await api<PermitDetail>(`/api/permits/${permit.id}/fees`, {
            method: 'POST',
            body: JSON.stringify({
              entry_type: feeType,
              category: feeType === 'fee' ? feeCategory : 'other',
              description: feeDesc.trim(),
              amount_dollars: amt,
              payment_method: feeMethod.trim(),
              reference_number: feeRef.trim(),
            }),
          });
          setFeeDesc('');
          setFeeAmt('');
          setFeeMethod('');
          setFeeRef('');
          onUpdated(updated);
          showToast(feeType === 'payment' || feeType === 'escrow_deposit' ? paymentMessage(permit, updated) : 'Ledger entry recorded', 'ok');
        } catch (err) {
          setEntryError(err);
        } finally {
          setBusy(false);
        }
      }}
    >
      <FormError error={entryError} />
      {(feeType === 'refund' || feeType === 'escrow_refund') && (
        <p className="error-msg" role="note">
          This only records the refund. No money is sent back to a card. If the money was paid by card, also refund it in Stripe or your card terminal.
        </p>
      )}
      <div className="field field-grow">
        <label htmlFor={`fee-entry-type-${permit.id}`}>Entry Type</label>
        <select id={`fee-entry-type-${permit.id}`} name="entry_type" value={feeType} onChange={(e) => chooseType(e.target.value)}>
          <option value="fee">Fee Assessed</option>
          <option value="payment">Payment Received</option>
          <option value="refund">Payment Refund / Correction</option>
          <option value="escrow_deposit">Escrow Deposit</option>
          <option value="escrow_refund">Escrow Refund / Release</option>
          <option value="waiver">Fee Waiver / Credit</option>
        </select>
      </div>
      {feeType === 'fee' && (
        <div className="field field-grow">
          <label htmlFor={`fee-cat-${permit.id}`}>Category</label>
          <select id={`fee-cat-${permit.id}`} name="category" value={feeCategory} onChange={(e) => setFeeCategory(e.target.value)}>
            {Object.entries(FEE_CATEGORY_LABELS).map(([k, lbl]) => (
              <option key={k} value={k}>{lbl}</option>
            ))}
          </select>
        </div>
      )}
      <div className="field field-wide">
        <label htmlFor={`fee-desc-${permit.id}`}>Description (required)</label>
        <input id={`fee-desc-${permit.id}`} required placeholder="e.g. Application Fee, Engineering Review, Check Payment" name="description" value={feeDesc} onChange={(e) => setFeeDesc(e.target.value)} />
      </div>
      <div className="field field-short">
        <label htmlFor={`fee-amt-${permit.id}`}>Amount ($) (required)</label>
        <input id={`fee-amt-${permit.id}`} ref={amountRef} required type="number" step="0.01" min="0.01" placeholder="0.00" name="amount_dollars" value={feeAmt} onChange={(e) => setFeeAmt(e.target.value)} />
      </div>
      <div className="field field-grow">
        <label htmlFor={`fee-method-${permit.id}`}>Payment Method</label>
        <input id={`fee-method-${permit.id}`} placeholder="Check / Card" name="payment_method" value={feeMethod} onChange={(e) => setFeeMethod(e.target.value)} />
      </div>
      <div className="field field-grow">
        <label htmlFor={`fee-ref-${permit.id}`}>Ref / Check #</label>
        <input id={`fee-ref-${permit.id}`} placeholder="Ref #" name="reference_number" value={feeRef} onChange={(e) => setFeeRef(e.target.value)} />
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={busy}>+ Add Fee / Entry</BusyButton>
    </form>
  );
}
