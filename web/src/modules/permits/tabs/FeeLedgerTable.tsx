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
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import { centsToAmount, formatCents, readCents } from '../../../core/money.js';
import RowActions from '../../../core/RowActions.jsx';
import { FEE_CATEGORY_LABELS } from './feeLedgerFormat.js';
import MarkPaidForm from './MarkPaidForm.jsx';
import type { FeeEntry, PermitDetail } from '../detailTypes.js';

/** The itemized entries, where staff adjust, waive or remove them. */
export default function FeeLedgerTable({ permit, entries, isManager, busy, setBusy, onUpdated }: {
  permit: PermitDetail; entries: FeeEntry[]; isManager?: boolean; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const [editError, setEditError] = useState<unknown>(null);
  const [editingEntryId, setEditingEntryId] = useState<number | null>(null);
  const [editAmt, setEditAmt] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [payingEntryId, setPayingEntryId] = useState<number | null>(null);
  const showToast = useToast();

  return (
    <>
      {!entries.length ? (
        <EmptyState>No itemized fee or escrow entries recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit fees" className="table-scroll prm-fit-table">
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
                      <input aria-label="Edit fee amount" name="amount_dollars" inputMode="decimal" value={editAmt} onChange={(e) => setEditAmt(e.target.value)} />
                      <BusyButton
                        type="button"
                        className="btn sm primary"
                        aria-label={`Save fee ${fe.description || fe.id}`}
                        busy={busy}
                        onClick={async () => {
                          const wrong = [
                            ...(editDesc.trim() ? [] : [{ loc: ['body', 'description'], msg: 'Enter a description' }]),
                            ...(readCents(editAmt) ? [] : [{ loc: ['body', 'amount_dollars'], msg: 'Enter an amount above zero. To charge nothing, waive the fee.' }]),
                          ];
                          setEditError(wrong.length ? validationError(wrong) : null);
                          if (wrong.length) return;
                          setBusy(true);
                          try {
                            const updated = await api<PermitDetail>(`/api/permits/${permit.id}/fees/${fe.id}`, {
                              method: 'PATCH',
                              body: JSON.stringify({ description: editDesc.trim(), amount_dollars: editAmt }),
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
                  {payingEntryId === fe.id && fe.status === 'unpaid' && (
                    <MarkPaidForm permit={permit} fee={fe} busy={busy} setBusy={setBusy} onUpdated={onUpdated} onClose={() => setPayingEntryId(null)} />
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
                <td className="amount-cell">{formatCents(fe.amount_cents)}</td>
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
                              setPayingEntryId(null);
                              setEditError(null);
                              setEditDesc(fe.description);
                              setEditAmt(centsToAmount(fe.amount_cents));
                            }}
                          >
                            Adjust
                          </button>
                          {Number(fe.owed_cents) > 0 && (
                            <button type="button" className="btn sm" aria-label={`Mark fee ${fe.description} paid`} onClick={() => setPayingEntryId(fe.id)}>
                              Mark Paid
                            </button>
                          )}
                          <BusyButton
                            type="button"
                            className="btn sm"
                            aria-label={`Waive fee ${fe.description}`}
                            busy={busy}
                            onClick={async () => {
                              if (!(await confirmAction({ message: `Waive "${fe.description}" (${formatCents(fe.amount_cents)})?`, confirmLabel: 'Waive Fee' }))) return;
                              setBusy(true);
                              try {
                                const updated = await api<PermitDetail>(`/api/permits/${permit.id}/fees/${fe.id}`, {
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
                            if (!(await confirmAction({ message: `Remove "${fe.description}" (${formatCents(fe.amount_cents)}) from the ledger?`, confirmLabel: 'Remove', danger: true }))) return;
                            setBusy(true);
                            try {
                              onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/fees/${fe.id}`, { method: 'DELETE' }));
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
    </>
  );
}
