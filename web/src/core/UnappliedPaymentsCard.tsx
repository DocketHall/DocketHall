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

import React, { useCallback, useState } from 'react';
import type { FormEvent } from 'react';
import { api, formatDate } from './api.js';
import DataTable from './DataTable.jsx';
import { paidItemLabel, postPayment } from './billPayments.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';
import { useLoad } from './useLoad.js';
import LoadError from './LoadError.jsx';

interface UnappliedPayment {
  id: number;
  created_at: string;
  amount: string;
  amount_cents: number;
  currency: string;
  reason: string;
  session_id: string;
  item_type: string;
  item_id: number;
  bill_type: string;
  reference_number: string;
}

/** Online payments that were received but could not be credited, with a way to settle each. */
export default function UnappliedPaymentsCard({ onResolved }: { onResolved?: () => void }) {
  const showToast = useToast();
  const [payments, setPayments] = useState<UnappliedPayment[]>([]);
  const [resolving, setResolving] = useState<UnappliedPayment | null>(null);
  const [form, setForm] = useState({ action: 'apply_to_bill', reference_number: '', note: '' });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>('');

  const fetchPayments = useCallback(async () => {
    const data = await api('/api/payments/unapplied');
    setPayments(Array.isArray(data) ? data : []);
  }, []);
  const { loadError, reload: load } = useLoad(fetchPayments, 'Could not check for payments that need attention.');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const done = await postPayment(`/api/payments/unapplied/${resolving?.id}/resolve`, {
        action: form.action,
        note: form.note.trim(),
        ...(form.action === 'apply_to_bill' ? { reference_number: form.reference_number.trim() } : {}),
      });
      if (!done) return;
      showToast('Payment resolved', 'ok');
      setResolving(null);
      await load();
      onResolved?.();
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  };

  if (loadError) {
    return (
      <LoadError message={loadError} onRetry={load} />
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
                    aria-label={`Resolve payment of ${p.amount} for ${p.reference_number || p.item_type}`}
                    onClick={() => {
                      setResolving(p);
                      setForm({ action: 'apply_to_bill', reference_number: '', note: '' });
                      setError('');
                    }}
                  >
                    Resolve
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
      {resolving && (
        <form onSubmit={submit} className="stack gap-above column-narrow">
          <h3 className="flush">Resolve {resolving.amount} payment</h3>
          <FormError error={error} fields={{ reference_number: 'unapplied-ref', note: 'unapplied-note', action: 'unapplied-action' }} />
          <div className="field">
            <label htmlFor="unapplied-action">What was done?</label>
            <select id="unapplied-action" value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })}>
              <option value="apply_to_bill">Apply it to a bill</option>
              <option value="refunded">Refunded in Stripe</option>
              <option value="other">Handled another way</option>
            </select>
          </div>
          {form.action === 'apply_to_bill' && (
            <div className="field">
              <label htmlFor="unapplied-ref">Bill reference #<RequiredMark /></label>
              <input id="unapplied-ref" required value={form.reference_number} onChange={(e) => setForm({ ...form, reference_number: e.target.value })} />
            </div>
          )}
          <div className="field">
            <label htmlFor="unapplied-note">Note {form.action === 'other' ? <RequiredMark /> : '(optional)'}</label>
            <input id="unapplied-note" required={form.action === 'other'} maxLength={500} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Saving…' : 'Save'}</BusyButton>
            <BusyButton type="button" className="btn" busy={saving} onClick={() => setResolving(null)}>Cancel</BusyButton>
          </div>
        </form>
      )}
    </div>
  );
}
