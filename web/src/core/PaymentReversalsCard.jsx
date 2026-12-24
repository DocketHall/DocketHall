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
import { api, formatDate } from './api.js';
import DataTable from './DataTable.jsx';
import { paidItemLabel } from './billPayments.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';
import { useLoad } from './useLoad.js';

const KIND_LABELS = { dispute: 'Disputed', refund: 'Refunded in Stripe' };

/** Online payments that were disputed with the card company or refunded in Stripe, until staff have dealt with each. */
export default function PaymentReversalsCard() {
  const showToast = useToast();
  const [reversals, setReversals] = useState([]);
  const [handling, setHandling] = useState(null);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const fetchReversals = useCallback(async () => {
    const data = await api('/api/payments/reversals');
    setReversals(Array.isArray(data) ? data : []);
  }, []);
  const { loadError, reload: load } = useLoad(fetchReversals, 'Could not check for disputed and refunded payments.');

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      await api(`/api/payments/reversals/${handling.id}/resolve`, { method: 'POST', body: JSON.stringify({ note: note.trim() }) });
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
      <div className="error-msg" role="alert">
        {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
      </div>
    );
  }
  if (!reversals.length) return null;

  return (
    <div className="card" style={{ borderLeft: '4px solid var(--cd-amber-600)' }}>
      <h2 style={{ marginTop: 0 }}>Disputed and Refunded Payments ({reversals.length})</h2>
      <p className="muted" style={{ marginTop: 0 }}>
        Stripe reported these after the payment was credited. Nothing was changed here: answer a dispute in Stripe, and if the money
        went back, record the refund and decide whether the permit or reservation still stands.
      </p>
      <div role="region" aria-label="Disputed and refunded payments" tabIndex={0} style={{ overflowX: 'auto' }}>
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
                <td style={{ wordBreak: 'break-all' }}><code>{r.stripe_id}</code></td>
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
        <form onSubmit={submit} style={{ display: 'grid', gap: '.65rem', marginTop: '.85rem', maxWidth: 520 }}>
          <h3 style={{ margin: 0 }}>{paidItemLabel(handling)}: {handling.amount}</h3>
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
