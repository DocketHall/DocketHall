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
import { useWatch } from 'react-hook-form';
import Field from './Field.jsx';
import { api, formatDate } from './api.js';
import DataTable from './DataTable.jsx';
import { paidItemLabel } from './billPayments.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import Form from './Form.jsx';
import { useAppForm } from './form.js';
import { listOf, refresh } from './loaded.js';
import { useApi } from './useApi.js';
import LoadError from './LoadError.jsx';
import type { OkOut, UnappliedPaymentOut } from './apiTypes/index.js';

type UnappliedPayment = UnappliedPaymentOut;

/** Online payments that were received but could not be credited, with a way to settle each. */
export default function UnappliedPaymentsCard() {
  const { data, error: loadError, reload } = useApi<UnappliedPaymentOut[]>('/api/payments/unapplied', { fallback: 'Could not check for payments that need attention.' });
  const payments = listOf(data);
  const [resolving, setResolving] = useState<UnappliedPayment | null>(null);

  if (loadError) {
    return (
      <LoadError message={loadError} onRetry={reload} />
    );
  }
  if (!payments.length) return null;

  return (
    <div className="card needs-attention">
      <h2 className="mt-0">Online Payments Needing Attention ({payments.length})</h2>
      <p className="muted mt-0">
        These payers were charged, but the payment could not be credited. Apply each one to a bill, or refund it in Stripe and record that here.
      </p>
      <div role="region" aria-label="Online payments needing attention" tabIndex={0} className="table-scroll">
        <DataTable aria-label="Online payments needing attention">
          <thead>
            <tr>
              <th scope="col">Received</th>
              <th scope="col">Paid For</th>
              <th scope="col">Amount</th>
              <th scope="col">Reason</th>
              <th scope="col">Stripe Session</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {payments.map((p) => (
              <tr key={p.id}>
                <td>{formatDate(p.created_at)}</td>
                <td>{paidItemLabel(p)}</td>
                <td><strong>{p.amount}</strong>{p.currency && p.currency !== 'usd' ? ` ${p.currency.toUpperCase()}` : ''}</td>
                <td>{p.reason}</td>
                <td className="wrap-anywhere"><code>{p.session_id}</code></td>
                <td>
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`Resolve payment of ${p.amount} for ${paidItemLabel(p)}`}
                    onClick={() => setResolving(p)}
                  >
                    Resolve
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
      {resolving && <ResolveForm key={resolving.id} payment={resolving} onClose={() => setResolving(null)} />}
    </div>
  );
}

/** What was done about one payment. */
function ResolveForm({ payment, onClose }: { payment: UnappliedPayment; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { action: 'apply_to_bill', reference_number: '', note: '' },
    send: ({ action, reference_number, note }) => api<OkOut>(`/api/payments/unapplied/${payment.id}/resolve`, {
      method: 'POST',
      body: { action, note: note.trim(), ...(action === 'apply_to_bill' ? { reference_number: reference_number.trim() } : {}) },
    }),
    done: async () => {
      showToast('Payment resolved', 'ok');
      onClose();
      await refresh('/api/payments');
    },
  });
  const action = useWatch({ control: form.control, name: 'action' });
  return (
    <Form of={form} className="stack gap-above column-narrow">
      <h3 className="flush">Resolve {payment.amount} payment</h3>
      <div className="field">
        <label htmlFor="unapplied-action">What was done?</label>
        <select id="unapplied-action" {...form.register('action')}>
          <option value="apply_to_bill">Apply it to a bill</option>
          <option value="refunded">Refunded in Stripe</option>
          <option value="other">Handled another way</option>
        </select>
      </div>
      {action === 'apply_to_bill' && (
        <Field label="Bill reference #" required>
          <input id="unapplied-ref" {...form.register('reference_number')} />
        </Field>
      )}
      <div className="field">
        <label htmlFor="unapplied-note">Note {action === 'other' ? <RequiredMark /> : '(optional)'}</label>
        <input id="unapplied-note" required={action === 'other'} maxLength={500} {...form.register('note')} />
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save'}</BusyButton>
        <BusyButton type="button" className="btn" busy={form.busy} onClick={onClose}>Cancel</BusyButton>
      </div>
    </Form>
  );
}
