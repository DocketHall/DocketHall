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
import TermTip from '../TermTip.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import RowActions from '../../../core/RowActions.jsx';

const FEE_CATEGORY_LABELS = {
  base_permit: 'Base Permit',
  state_surcharge: 'State Surcharge',
  admin: 'Admin',
  planner: 'Planner',
  engineer: 'Engineer',
  consultant: 'Consultant',
  other: 'Other',
};

export default function PermitFeesTab({ permit, me = null, isManager, onUpdated }) {
  const [entryError, setEntryError] = useState(null);
  const [calcError, setCalcError] = useState(null);
  const [editError, setEditError] = useState(null);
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
      <div className="between section-heading">
        <h2>Itemized Fee &amp; Escrow Ledger</h2>
        <div className="actions">
          <a className="btn sm" href={`/api/permits/${permit.id}/receipt`} target="_blank" rel="noreferrer">
            Download Receipt or Fee Statement PDF
          <span className="sr-only"> (opens in new tab)</span></a>
          {!isManager && (
            <RequestAccessibleVersionButton documentTitle={`Receipt for permit ${permit.permit_number}`} documentUrl={`/api/permits/${permit.id}/receipt`} me={me} />
          )}
        </div>
      </div>

      <div className="cluster gap-below">
        <div className="surface box-pad-sm grow min-xs">
          <div className="muted">Fees Assessed</div>
          <strong>{fmt(fs.fees_assessed_cents)}</strong>
        </div>
        <div className="surface box-pad-sm grow min-xs">
          <div className="muted">Payments &amp; Waivers</div>
          <strong>{fmt((fs.payments_cents || 0) + (fs.waivers_cents || 0))}</strong>
        </div>
        <div className={`${(fs.balance_due_cents || 0) > 0 ? 'box-warn' : 'box-success'} box-pad-sm grow min-xs`}>
          <div className="muted">Balance Due</div>
          <strong>{fmt(fs.balance_due_cents)}</strong>
        </div>
        <div className="box-info box-pad-sm grow min-xs">
          <div className="muted"><TermTip term="Escrow" tip={undefined}>{undefined}</TermTip> Held</div>
          <strong>{fmt(fs.escrow_held_cents)}</strong>
          {(fs.escrow_due_cents || 0) > 0 && (
            <div className="help-text text-warn">{fmt(fs.escrow_due_cents)} still due before issuance</div>
          )}
        </div>
      </div>

      {isManager && (
        <>
          <div className="subpanel">
            <div className="row-title"><h3 className="plain-heading">Automated Valuation / Sq-Ft Fee Calculator</h3></div>
            <FormError
              error={calcError}
              fields={{ valuation_dollars: `fee-calc-val-${permit.id}`, square_feet: `fee-calc-sqft-${permit.id}`, plan_review_pct: `fee-calc-pct-${permit.id}` }}
            />
            <div className="row inline-entry">
              <div className="field field-grow">
                <label htmlFor={`fee-calc-val-${permit.id}`}>Valuation ($)</label>
                <input id={`fee-calc-val-${permit.id}`} type="number" min="0" placeholder="e.g. 50000" value={calcVal} onChange={(e) => setCalcVal(e.target.value)} />
              </div>
              <div className="field field-grow">
                <label htmlFor={`fee-calc-sqft-${permit.id}`}>OR Sq. Ft.</label>
                <input id={`fee-calc-sqft-${permit.id}`} type="number" min="0" placeholder="e.g. 1200" value={calcSqft} onChange={(e) => setCalcSqft(e.target.value)} />
              </div>
              <div className="field field-short">
                <label htmlFor={`fee-calc-pct-${permit.id}`}>Plan Review %</label>
                <input id={`fee-calc-pct-${permit.id}`} type="number" min="0" max="100" value={calcPlanPct} onChange={(e) => setCalcPlanPct(e.target.value)} />
              </div>
              <BusyButton
                type="button"
                className="btn sm"
                busy={busy || (!Number(calcVal) && !Number(calcSqft))}
                onClick={async () => {
                  setCalcError(null);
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
                    setCalcError(err);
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
            className="row entry-form"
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
            <div className="field field-grow">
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
              <input id={`fee-amt-${permit.id}`} required type="number" step="0.01" min="0.01" placeholder="150.00" name="amount_dollars" value={feeAmt} onChange={(e) => setFeeAmt(e.target.value)} />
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
          {!entries.length && Number(fs.fees_assessed_cents) > 0 && (
            <p className="muted flush-top">
              This permit has a quoted fee of {fmt(fs.fees_assessed_cents)}. Itemized fees you add here replace the quote;
              payments and waivers are applied to it.
            </p>
          )}
        </>
      )}

      {!entries.length ? (
        <EmptyState>No itemized fee or escrow entries recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit fees" className="table-scroll">
        <DataTable aria-label="Permit fees">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Type / Category</th>
              <th scope="col">Description</th>
              <th scope="col">Status</th>
              <th scope="col">Method / Ref</th>
              <th scope="col" className="amount-cell">Amount</th>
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
                    <span className="badge gap-left">
                      {FEE_CATEGORY_LABELS[fe.category] || fe.category}
                    </span>
                  )}
                </td>
                <td>
                  {editingEntryId === fe.id ? (
                    <div className="row inline-row">
                      <FormError error={editError} />
                      <input aria-label="Edit fee description" name="description" value={editDesc} onChange={(e) => setEditDesc(e.target.value)} />
                      <input aria-label="Edit fee amount" name="amount_dollars" type="number" step="0.01" min="0.01" value={editAmt} onChange={(e) => setEditAmt(e.target.value)} />
                      <BusyButton
                        type="button"
                        className="btn sm primary"
                        aria-label={`Save fee ${fe.description || fe.id}`}
                        busy={busy}
                        onClick={async () => {
                          const parsed = parseFloat(editAmt);
                          const wrong = [
                            ...(editDesc.trim() ? [] : [{ loc: ['body', 'description'], msg: 'Enter a description' }]),
                            ...(parsed > 0 ? [] : [{ loc: ['body', 'amount_dollars'], msg: 'Enter an amount above zero. To charge nothing, waive the fee.' }]),
                          ];
                          setEditError(wrong.length ? validationError(wrong) : null);
                          if (wrong.length) return;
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
                            setEditError(err);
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
                <td className="amount-cell">{fmt(fe.amount_cents)}</td>
                {isManager && (
                  <td>
                    <RowActions label={`More actions for ledger entry ${fe.description}`}>
                      {fe.entry_type === 'fee' && fe.status === 'unpaid' && editingEntryId !== fe.id && (
                        <>
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Adjust fee ${fe.description}`}
                            onClick={() => {
                              setEditingEntryId(fe.id);
                              setEditError(null);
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
                    </RowActions>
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
