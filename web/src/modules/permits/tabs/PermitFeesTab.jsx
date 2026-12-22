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
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import TermTip from '../../../core/TermTip.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';

const FEE_CATEGORY_LABELS = {
  base_permit: 'Base Permit',
  state_surcharge: 'State Surcharge',
  admin: 'Admin',
  planner: 'Planner',
  engineer: 'Engineer',
  consultant: 'Consultant',
  other: 'Other',
};

export default function PermitFeesTab({ permit, isManager, onUpdated }) {
  const [entryError, setEntryError] = useState(null);
  const [feeType, setFeeType] = useState('fee');
  const [feeCategory, setFeeCategory] = useState('consultant');
  const [feeDesc, setFeeDesc] = useState('');
  const [feeAmt, setFeeAmt] = useState('');
  const [feeMethod, setFeeMethod] = useState('');
  const [feeRef, setFeeRef] = useState('');
  const [editingEntryId, setEditingEntryId] = useState(null);
  const [editAmt, setEditAmt] = useState('');
  const [editDesc, setEditDesc] = useState('');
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
        <span className="sr-only"> (opens in new tab)</span></a>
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
          {(fs.escrow_due_cents || 0) > 0 && (
            <div style={{ fontSize: '.78rem', color: '#92400e' }}>{fmt(fs.escrow_due_cents)} still due before issuance</div>
          )}
        </div>
      </div>

      {isManager && (
        <>
          <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: '.7rem .85rem', marginBottom: '1rem', background: '#f8fafc' }}>
            <strong style={{ display: 'block', fontSize: '.88rem', marginBottom: '.45rem' }}>Automated Valuation / Sq-Ft Fee Calculator</strong>
            <div className="row" style={{ alignItems: 'flex-end', gap: '.5rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 130 }}>
                <label htmlFor={`fee-calc-val-${permit.id}`}>Valuation ($)</label>
                <input id={`fee-calc-val-${permit.id}`} type="number" min="0" placeholder="e.g. 50000" value={calcVal} onChange={(e) => setCalcVal(e.target.value)} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 120 }}>
                <label htmlFor={`fee-calc-sqft-${permit.id}`}>OR Sq. Ft.</label>
                <input id={`fee-calc-sqft-${permit.id}`} type="number" min="0" placeholder="e.g. 1200" value={calcSqft} onChange={(e) => setCalcSqft(e.target.value)} />
              </div>
              <div className="field" style={{ width: 120 }}>
                <label htmlFor={`fee-calc-pct-${permit.id}`}>Plan Review %</label>
                <input id={`fee-calc-pct-${permit.id}`} type="number" min="0" max="100" value={calcPlanPct} onChange={(e) => setCalcPlanPct(e.target.value)} />
              </div>
              <BusyButton
                type="button"
                className="btn sm"
                busy={busy || (!Number(calcVal) && !Number(calcSqft))}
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
              </BusyButton>
            </div>
          </div>
          <form
            className="row"
            style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
            onSubmit={async (e) => {
              e.preventDefault();
              setEntryError(null);
              const amt = parseFloat(feeAmt);
              if (!feeDesc.trim() || Number.isNaN(amt) || amt <= 0) return;
              setBusy(true);
              try {
                const updated = await api(`/api/permits/${permit.id}/fees`, {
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
                showToast('Ledger entry recorded', 'ok');
              } catch (err) {
                setEntryError(err);
              } finally {
                setBusy(false);
              }
            }}
          >
            <FormError error={entryError} />
            <div className="field" style={{ minWidth: 150 }}>
              <label htmlFor={`fee-entry-type-${permit.id}`}>Entry Type</label>
              <select id={`fee-entry-type-${permit.id}`} name="entry_type" value={feeType} onChange={(e) => setFeeType(e.target.value)}>
                <option value="fee">Fee Assessed</option>
                <option value="payment">Payment Received</option>
                <option value="refund">Payment Refund / Correction</option>
                <option value="escrow_deposit">Escrow Deposit</option>
                <option value="escrow_refund">Escrow Refund / Release</option>
                <option value="waiver">Fee Waiver / Credit</option>
              </select>
            </div>
            {feeType === 'fee' && (
              <div className="field" style={{ minWidth: 145 }}>
                <label htmlFor={`fee-cat-${permit.id}`}>Category</label>
                <select id={`fee-cat-${permit.id}`} name="category" value={feeCategory} onChange={(e) => setFeeCategory(e.target.value)}>
                  {Object.entries(FEE_CATEGORY_LABELS).map(([k, lbl]) => (
                    <option key={k} value={k}>{lbl}</option>
                  ))}
                </select>
              </div>
            )}
            <div className="field" style={{ flex: 2, minWidth: 180 }}>
              <label htmlFor={`fee-desc-${permit.id}`}>Description (required)</label>
              <input id={`fee-desc-${permit.id}`} required placeholder="e.g. Application Fee, Engineering Review, Check Payment" name="description" value={feeDesc} onChange={(e) => setFeeDesc(e.target.value)} />
            </div>
            <div className="field" style={{ width: 110 }}>
              <label htmlFor={`fee-amt-${permit.id}`}>Amount ($) (required)</label>
              <input id={`fee-amt-${permit.id}`} required type="number" step="0.01" min="0.01" placeholder="150.00" name="amount_dollars" value={feeAmt} onChange={(e) => setFeeAmt(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: 120 }}>
              <label htmlFor={`fee-method-${permit.id}`}>Method</label>
              <input id={`fee-method-${permit.id}`} placeholder="Check / Card" name="payment_method" value={feeMethod} onChange={(e) => setFeeMethod(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: 120 }}>
              <label htmlFor={`fee-ref-${permit.id}`}>Ref / Check #</label>
              <input id={`fee-ref-${permit.id}`} placeholder="Ref #" name="reference_number" value={feeRef} onChange={(e) => setFeeRef(e.target.value)} />
            </div>
            <BusyButton type="submit" className="btn sm primary" busy={busy}>+ Add Fee / Entry</BusyButton>
          </form>
          {!entries.length && Number(fs.fees_assessed_cents) > 0 && (
            <p className="muted" style={{ marginTop: 0, fontSize: '.84rem' }}>
              This permit has a quoted fee of {fmt(fs.fees_assessed_cents)}. Itemized fees you add here replace the quote;
              payments and waivers are applied to it.
            </p>
          )}
        </>
      )}

      {!entries.length ? (
        <EmptyState>No itemized fee or escrow entries recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit fees" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Permit fees">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Type / Category</th>
              <th scope="col">Description</th>
              <th scope="col">Status</th>
              <th scope="col">Method / Ref</th>
              <th scope="col" style={{ textAlign: 'right' }}>Amount</th>
              {isManager && <th scope="col">Actions</th>}
            </tr>
          </thead>
          <tbody>
            {entries.map((fe) => (
              <tr key={fe.id}>
                <td>{formatDate(fe.created_at)}</td>
                <td>
                  <span className="badge neutral">{formatStatusLabel(fe.entry_type)}</span>
                  {fe.entry_type === 'fee' && fe.category && (
                    <span className="badge" style={{ marginLeft: 4 }}>
                      {FEE_CATEGORY_LABELS[fe.category] || fe.category}
                    </span>
                  )}
                </td>
                <td>
                  {editingEntryId === fe.id ? (
                    <div className="row" style={{ gap: '.35rem', alignItems: 'center' }}>
                      <input aria-label="Edit fee description" value={editDesc} onChange={(e) => setEditDesc(e.target.value)} style={{ minWidth: 140 }} />
                      <input aria-label="Edit fee amount" type="number" step="0.01" min="0.01" value={editAmt} onChange={(e) => setEditAmt(e.target.value)} style={{ width: 90 }} />
                      <BusyButton
                        type="button"
                        className="btn sm primary"
                        aria-label={`Save fee ${fe.description || fe.id}`}
                        busy={busy}
                        onClick={async () => {
                          const parsed = parseFloat(editAmt);
                          if (!editDesc.trim() || Number.isNaN(parsed) || parsed <= 0) return;
                          setBusy(true);
                          try {
                            const updated = await api(`/api/permits/${permit.id}/fees/${fe.id}`, {
                              method: 'PATCH',
                              body: JSON.stringify({ description: editDesc.trim(), amount_dollars: parsed }),
                            });
                            setEditingEntryId(null);
                            onUpdated(updated);
                            showToast('Fee item updated', 'ok');
                          } catch (err) {
                            showToast(err.message, 'error');
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Save
                      </BusyButton>
                      <button type="button" className="btn sm" aria-label={`Cancel editing fee ${fe.description || fe.id}`} onClick={() => setEditingEntryId(null)}>Cancel</button>
                    </div>
                  ) : (
                    fe.description
                  )}
                </td>
                <td>
                  {fe.entry_type === 'fee' ? (
                    <span className={`badge ${fe.status === 'paid' ? 'ok' : (fe.status === 'waived' ? 'draft' : 'warn')}`}>
                      {fe.status || 'unpaid'}
                    </span>
                  ) : '—'}
                </td>
                <td className="muted">{[fe.payment_method, fe.reference_number].filter(Boolean).join(' · ') || '—'}</td>
                <td style={{ textAlign: 'right', fontWeight: 600 }}>{fmt(fe.amount_cents)}</td>
                {isManager && (
                  <td>
                    <div className="actions" style={{ gap: '.3rem' }}>
                      {fe.entry_type === 'fee' && fe.status === 'unpaid' && editingEntryId !== fe.id && (
                        <>
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Adjust fee ${fe.description}`}
                            onClick={() => {
                              setEditingEntryId(fe.id);
                              setEditDesc(fe.description);
                              setEditAmt((fe.amount_cents / 100).toFixed(2));
                            }}
                          >
                            Adjust
                          </button>
                          <BusyButton
                            type="button"
                            className="btn sm"
                            aria-label={`Waive fee ${fe.description}`}
                            busy={busy}
                            onClick={async () => {
                              if (!(await confirmAction({ message: `Waive "${fe.description}" (${fmt(fe.amount_cents)})?`, confirmLabel: 'Waive Fee' }))) return;
                              setBusy(true);
                              try {
                                const updated = await api(`/api/permits/${permit.id}/fees/${fe.id}`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ status: 'waived' }),
                                });
                                onUpdated(updated);
                                showToast('Fee item waived', 'ok');
                              } finally {
                                setBusy(false);
                              }
                            }}
                          >
                            Waive
                          </BusyButton>
                        </>
                      )}
                      {!['payment', 'refund'].includes(fe.entry_type) && (
                        <BusyButton
                          type="button"
                          className="btn sm danger"
                          aria-label={`Remove ledger entry ${fe.description}`}
                          busy={busy}
                          onClick={async () => {
                            if (!(await confirmAction({ message: `Remove "${fe.description}" (${fmt(fe.amount_cents)}) from the ledger?`, confirmLabel: 'Remove', danger: true }))) return;
                            setBusy(true);
                            try {
                              onUpdated(await api(`/api/permits/${permit.id}/fees/${fe.id}`, { method: 'DELETE' }));
                            } finally {
                              setBusy(false);
                            }
                          }}
                        >
                          Remove
                        </BusyButton>
                      )}
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
