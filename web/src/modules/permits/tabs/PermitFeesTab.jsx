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
import { api, formatDate } from '../../../core/api.js';
import TermTip from '../../../core/TermTip.jsx';
import { useToast } from '../../../core/toast.jsx';

export default function PermitFeesTab({ permit, isManager, onUpdated }) {
  const [feeType, setFeeType] = useState('fee');
  const [feeDesc, setFeeDesc] = useState('');
  const [feeAmt, setFeeAmt] = useState('');
  const [feeMethod, setFeeMethod] = useState('');
  const [feeRef, setFeeRef] = useState('');
  const [calcVal, setCalcVal] = useState('');
  const [calcSqft, setCalcSqft] = useState('');
  const [calcPlanPct, setCalcPlanPct] = useState('65');
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const fs = permit.fee_summary || {};
  const entries = permit.fee_entries || [];
  const fmt = (c) => `$${((Number(c) || 0) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h2 style={{ margin: 0 }}>Itemized Fee &amp; Escrow Ledger</h2>
        <a className="btn sm" href={`/api/permits/${permit.id}/receipt`} target="_blank" rel="noreferrer">
          Download Receipt PDF
        </a>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '.65rem', marginBottom: '1rem' }}>
        <div style={{ padding: '.65rem .8rem', border: '1px solid #e2e8f0', borderRadius: 8, background: '#f8fafc' }}>
          <div className="muted" style={{ fontSize: '.78rem' }}>Fees Assessed</div>
          <strong style={{ fontSize: '1.1rem' }}>{fmt(fs.fees_assessed_cents)}</strong>
        </div>
        <div style={{ padding: '.65rem .8rem', border: '1px solid #e2e8f0', borderRadius: 8, background: '#f8fafc' }}>
          <div className="muted" style={{ fontSize: '.78rem' }}>Payments &amp; Waivers</div>
          <strong style={{ fontSize: '1.1rem' }}>{fmt((fs.payments_cents || 0) + (fs.waivers_cents || 0))}</strong>
        </div>
        <div style={{ padding: '.65rem .8rem', border: '1px solid #e2e8f0', borderRadius: 8, background: (fs.balance_due_cents || 0) > 0 ? '#fffbeb' : '#f0fdf4' }}>
          <div className="muted" style={{ fontSize: '.78rem' }}>Balance Due</div>
          <strong style={{ fontSize: '1.1rem' }}>{fmt(fs.balance_due_cents)}</strong>
        </div>
        <div style={{ padding: '.65rem .8rem', border: '1px solid #e2e8f0', borderRadius: 8, background: '#eff6ff' }}>
          <div className="muted" style={{ fontSize: '.78rem' }}><TermTip term="Escrow" /> Held</div>
          <strong style={{ fontSize: '1.1rem' }}>{fmt(fs.escrow_held_cents)}</strong>
        </div>
      </div>

      {isManager && (
        <>
          <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: '.7rem .85rem', marginBottom: '1rem', background: '#f8fafc' }}>
            <strong style={{ display: 'block', fontSize: '.88rem', marginBottom: '.45rem' }}>Automated Valuation / Sq-Ft Fee Calculator</strong>
            <div className="row" style={{ alignItems: 'flex-end', gap: '.5rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 130 }}>
                <label>Valuation ($)</label>
                <input type="number" min="0" placeholder="e.g. 50000" value={calcVal} onChange={(e) => setCalcVal(e.target.value)} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 120 }}>
                <label>OR Sq. Ft.</label>
                <input type="number" min="0" placeholder="e.g. 1200" value={calcSqft} onChange={(e) => setCalcSqft(e.target.value)} />
              </div>
              <div className="field" style={{ width: 120 }}>
                <label>Plan Review %</label>
                <input type="number" min="0" max="100" value={calcPlanPct} onChange={(e) => setCalcPlanPct(e.target.value)} />
              </div>
              <button
                type="button"
                className="btn sm"
                disabled={busy || (!Number(calcVal) && !Number(calcSqft))}
                onClick={async () => {
                  setBusy(true);
                  try {
                    const updated = await api(`/api/permits/${permit.id}/fees/calculate`, {
                      method: 'POST',
                      body: JSON.stringify({
                        valuation_dollars: Number(calcVal) || 0,
                        square_feet: Number(calcSqft) || 0,
                        plan_review_pct: Number(calcPlanPct) || 0,
                        add_to_ledger: true,
                      }),
                    });
                    onUpdated(updated);
                    showToast('Calculated permit & plan review fees added to ledger', 'ok');
                  } catch (err) {
                    showToast(err.message, 'error');
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Calculate &amp; Add to Ledger
              </button>
            </div>
          </div>
          <form
            className="row"
            style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
            onSubmit={async (e) => {
              e.preventDefault();
              const amt = parseFloat(feeAmt);
              if (!feeDesc.trim() || Number.isNaN(amt) || amt <= 0) return;
              setBusy(true);
              try {
                const updated = await api(`/api/permits/${permit.id}/fees`, {
                  method: 'POST',
                  body: JSON.stringify({
                    entry_type: feeType,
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
                showToast('Ledger entry recorded', 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            <div className="field" style={{ minWidth: 150 }}>
              <label>Entry Type</label>
              <select value={feeType} onChange={(e) => setFeeType(e.target.value)}>
                <option value="fee">Fee Assessed</option>
                <option value="payment">Payment Received</option>
                <option value="escrow_deposit">Escrow Deposit</option>
                <option value="escrow_refund">Escrow Refund / Release</option>
                <option value="waiver">Fee Waiver / Credit</option>
              </select>
            </div>
            <div className="field" style={{ flex: 2, minWidth: 180 }}>
              <label>Description</label>
              <input required placeholder="e.g. Application Fee, Escrow Deposit, Check Payment" value={feeDesc} onChange={(e) => setFeeDesc(e.target.value)} />
            </div>
            <div className="field" style={{ width: 110 }}>
              <label>Amount ($)</label>
              <input required type="number" step="0.01" min="0.01" placeholder="150.00" value={feeAmt} onChange={(e) => setFeeAmt(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: 120 }}>
              <label>Method</label>
              <input placeholder="Check / Card" value={feeMethod} onChange={(e) => setFeeMethod(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: 120 }}>
              <label>Ref / Check #</label>
              <input placeholder="Ref #" value={feeRef} onChange={(e) => setFeeRef(e.target.value)} />
            </div>
            <button type="submit" className="btn sm primary" disabled={busy}>+ Add Entry</button>
          </form>
        </>
      )}

      {!entries.length ? (
        <p className="muted">No itemized fee or escrow entries recorded yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Type</th>
              <th>Description</th>
              <th>Method / Ref</th>
              <th style={{ textAlign: 'right' }}>Amount</th>
              {isManager && <th>Actions</th>}
            </tr>
          </thead>
          <tbody>
            {entries.map((fe) => (
              <tr key={fe.id}>
                <td>{formatDate(fe.created_at)}</td>
                <td><span className="badge draft">{fe.entry_type.replace('_', ' ')}</span></td>
                <td>{fe.description}</td>
                <td className="muted">{[fe.payment_method, fe.reference_number].filter(Boolean).join(' · ') || '—'}</td>
                <td style={{ textAlign: 'right', fontWeight: 600 }}>{fmt(fe.amount_cents)}</td>
                {isManager && (
                  <td>
                    <button
                      type="button"
                      className="btn sm danger"
                      onClick={async () => onUpdated(await api(`/api/permits/${permit.id}/fees/${fe.id}`, { method: 'DELETE' }))}
                    >
                      Remove
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
