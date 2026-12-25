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
import { paidItemLabel } from './billPayments.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';
import { useLoad } from './useLoad.js';
import LoadError from './LoadError.jsx';

interface Reversal {
  id: number;
  created_at: string;
  kind: 'dispute' | 'refund' | 'refund_failed';
  amount: string;
  currency: string;
  reason: string;
  stripe_id: string;
  item_type: string;
  item_id: number;
  bill_type: string;
  reference_number: string;
}

const KIND_LABELS: Record<string, string> = { dispute: 'Disputed', refund: 'Refunded in Stripe', refund_failed: 'Refund failed' };

/** Online payments that were disputed or refunded in Stripe, and refunds that failed, until staff have dealt with each. */
export default function PaymentReversalsCard() {
  const showToast = useToast();
  const [reversals, setReversals] = useState<Reversal[]>([]);
  const [handling, setHandling] = useState<Reversal | null>(null);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>('');

  const fetchReversals = useCallback(async () => {
    const data = await api('/api/payments/reversals');
    setReversals(Array.isArray(data) ? data : []);
  }, []);
  const { loadError, reload: load } = useLoad(fetchReversals, 'Could not check for disputed and refunded payments.');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      await api(`/api/payments/reversals/${handling?.id}/resolve`, { method: 'POST', body: JSON.stringify({ note: note.trim() }) });
      showToast('Marked as handled', 'ok');
      setHandling(null);
      await load();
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
  if (!reversals.length) return null;

  return (
    <div className="card needs-attention">
      <h2 className="mt-0">Disputed and Refunded Payments ({reversals.length})</h2>
      <p className="muted mt-0">
        Stripe reported these after the payment was credited. Nothing was changed here: answer a dispute in Stripe, and if the money
        went back, record the refund and decide whether the permit or reservation still stands. A failed refund did not reach the payer:
        repay them another way.
      </p>
      <div role="region" aria-label="Disputed and refunded payments" tabIndex={0} className="table-scroll">
        <DataTable aria-label="Disputed and refunded payments">
          <thead>
            <tr>
              <th scope="col">Reported</th>
              <th scope="col">What Happened</th>
              <th scope="col">Paid For</th>
              <th scope="col">Amount</th>
              <th scope="col">Reason</th>
              <th scope="col">Stripe ID</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {reversals.map((r) => (
              <tr key={r.id}>
                <td>{formatDate(r.created_at)}</td>
                <td>{KIND_LABELS[r.kind] || r.kind}</td>
                <td>{paidItemLabel(r)}</td>
                <td><strong>{r.amount}</strong>{r.currency && r.currency !== 'usd' ? ` ${r.currency.toUpperCase()}` : ''}</td>
                <td>{r.reason}</td>
                <td className="wrap-anywhere"><code>{r.stripe_id}</code></td>
                <td>
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`Mark ${r.amount} for ${paidItemLabel(r)} as handled`}
                    onClick={() => { setHandling(r); setNote(''); setError(''); }}
                  >
                    Mark Handled
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
      {handling && (
        <form onSubmit={submit} className="stack gap-above column-narrow">
          <h3 className="flush">{paidItemLabel(handling)}: {handling.amount}</h3>
          <FormError error={error} fields={{ note: 'reversal-note' }} />
          <div className="field">
            <label htmlFor="reversal-note">What was done?<RequiredMark /></label>
            <input id="reversal-note" required maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Saving…' : 'Save'}</BusyButton>
            <BusyButton type="button" className="btn" busy={saving} onClick={() => setHandling(null)}>Cancel</BusyButton>
          </div>
        </form>
      )}
    </div>
  );
}
