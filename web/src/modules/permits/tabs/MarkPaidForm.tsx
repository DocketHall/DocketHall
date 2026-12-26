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

import React, { useState } from 'react';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import { paymentMessage } from './feeLedgerFormat.js';
import type { FeeEntry, PermitDetail } from '../detailTypes.js';

/** Asks what was paid toward one fee, and how. A smaller amount leaves the rest owing. */
export default function MarkPaidForm({ permit, fee, busy, setBusy, onUpdated, onClose }: {
  permit: PermitDetail; fee: FeeEntry; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void; onClose: () => void;
}) {
  const [error, setError] = useState<unknown>(null);
  const [amount, setAmount] = useState((Number(fee.owed_cents) / 100).toFixed(2));
  const [method, setMethod] = useState('');
  const [reference, setReference] = useState('');
  const showToast = useToast();

  return (
    <form
      className="row inline-row"
      noValidate
      onSubmit={async (e) => {
        e.preventDefault();
        const paid = parseFloat(amount);
        setError(paid > 0 ? null : validationError([{ loc: ['body', 'amount_paid_dollars'], msg: 'Enter the amount paid' }]));
        if (!(paid > 0)) return;
        setBusy(true);
        try {
          const updated = await api<PermitDetail>(`/api/permits/${permit.id}/fees/${fee.id}`, {
            method: 'PATCH',
            body: JSON.stringify({ status: 'paid', amount_paid_dollars: paid, payment_method: method.trim(), reference_number: reference.trim() }),
          });
          onClose();
          onUpdated(updated);
          showToast(paymentMessage(permit, updated), 'ok');
        } catch (err) {
          setError(err);
        } finally {
          setBusy(false);
        }
      }}
    >
      <FormError error={error} />
      <label className="field field-short">
        <span>Amount Paid ($)</span>
        <input name="amount_paid_dollars" type="number" step="0.01" min="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} />
      </label>
      <label className="field field-grow">
        <span>How It Was Paid</span>
        <input name="payment_method" placeholder="Check / Cash / Card" value={method} onChange={(e) => setMethod(e.target.value)} />
      </label>
      <label className="field field-grow">
        <span>Reference Number</span>
        <input name="reference_number" placeholder="Check or receipt #" value={reference} onChange={(e) => setReference(e.target.value)} />
      </label>
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Record Payment</BusyButton>
      <button type="button" className="btn sm" aria-label={`Cancel paying fee ${fee.description}`} onClick={onClose}>Cancel</button>
    </form>
  );
}
