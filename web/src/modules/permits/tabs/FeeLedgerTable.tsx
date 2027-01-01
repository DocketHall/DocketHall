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

import { useState } from 'react';
import StatusBadge from '../../../core/StatusBadge.jsx';
import Tag from '../../../core/Tag.jsx';
import { api, formatDate } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import { centsToAmount, formatCents, readCents } from '../../../core/money.js';
import RowActions from '../../../core/RowActions.jsx';
import { openInstead, useEditAddress } from '../../../core/useEditAddress.js';
import MarkPaidForm from './MarkPaidForm.jsx';
import type { FeeEntry, PermitDetail } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** A fee whose description and amount are being adjusted, in its row. */
function AdjustFee({ permit, fee, onUpdated, onClose }: {
  permit: PermitDetail; fee: FeeEntry; onUpdated: (permit: PermitDetail) => void; onClose: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: { description: fee.description, amount_dollars: centsToAmount(fee.amount_cents) },
    record: fee.id,
    send: async ({ description, amount_dollars }, { opened }) => {
      const wrong = [
        ...(description.trim() ? [] : [{ loc: ['body', 'description'], msg: 'Enter a description' }]),
        ...(readCents(amount_dollars) ? [] : [{ loc: ['body', 'amount_dollars'], msg: 'Enter an amount above zero. To charge nothing, waive the fee.' }]),
      ];
      if (wrong.length) throw validationError(wrong);
      return api<PermitDetailOut>(`/api/permits/${permit.id}/fees/${fee.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ description: description.trim(), amount_dollars }),
        opened: { description: opened.description, amount_cents: readCents(opened.amount_dollars) },
      });
    },
    done: (updated) => {
      onClose();
      onUpdated(updated);
      showToast('Fee item updated', 'ok');
    },
  });
  const name = fee.description || fee.id;
  return (
    <div className="row inline-row">
      <FormError error={form.error} />
      <input aria-label="Edit fee description" {...form.register('description')} />
      <input aria-label="Edit fee amount" inputMode="decimal" {...form.register('amount_dollars')} />
      <BusyButton type="button" className="btn sm primary" aria-label={`Save fee ${name}`} busy={form.busy} onClick={() => form.submit()}>Save</BusyButton>
      <button type="button" className="btn sm" aria-label={`Cancel editing fee ${name}`} onClick={onClose}>Cancel</button>
    </div>
  );
}

/** How money came or went, or the invoice that a consultant's cost is from. */
function methodOrInvoice(fe: FeeEntry) {
  return [
    fe.payment_method && inWords('payment_method', fe.payment_method),
    fe.reference_number,
    fe.invoice_ref && `Invoice ${fe.invoice_ref}`,
    fe.invoice_date && formatDate(fe.invoice_date),
  ].filter(Boolean).join(' · ') || '—';
}

/** The itemized entries, where staff adjust, waive or remove them. */
export default function FeeLedgerTable({ permit, entries, isManager, onUpdated }: {
  permit: PermitDetail; entries: FeeEntry[]; isManager?: boolean; onUpdated: (permit: PermitDetail) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [editingEntryId, setEditingEntryId] = useState<number | null>(null);
  const [payingEntryId, setPayingEntryId] = useState<number | null>(null);
  const showToast = useToast();
  const startEdit = (fe: FeeEntry) => {
    setEditingEntryId(fe.id);
    setPayingEntryId(null);
  };
  const close = () => setEditingEntryId(null);

  useEditAddress('fee', {
    rows: isManager ? entries.filter((fe) => fe.entry_type === 'fee' && fe.status === 'unpaid') : [],
    editingId: editingEntryId, open: startEdit, close,
  });

  async function change(fee: FeeEntry, request: { method: string; body?: unknown }, done: string) {
    setBusy(true);
    try {
      onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/fees/${fee.id}`, request));
      showToast(done, 'ok');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  }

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
                  <Tag>{inWords('fee_entry', fe.entry_type)}</Tag>
                  {['fee', 'escrow_charge'].includes(fe.entry_type) && fe.category && (
                    <Tag className="gap-left">
                      {inWords('fee_category', fe.category)}
                    </Tag>
                  )}
                </td>
                <td>
                  {editingEntryId === fe.id ? (
                    <AdjustFee key={fe.id} permit={permit} fee={fe} onUpdated={onUpdated} onClose={close} />
                  ) : (
                    fe.description
                  )}
                  {payingEntryId === fe.id && fe.status === 'unpaid' && (
                    <MarkPaidForm permit={permit} fee={fe} onUpdated={onUpdated} onClose={() => setPayingEntryId(null)} />
                  )}
                </td>
                <td>
                  {fe.entry_type === 'fee' ? (
                    <StatusBadge kind="payment_status" status={fe.status || 'unpaid'} />
                  ) : '—'}
                </td>
                <td className="muted">{methodOrInvoice(fe)}</td>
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
                            onClick={() => openInstead(() => startEdit(fe))}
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
                            onClick={() => change(fe, { method: 'PATCH', body: { status: 'waived' } }, 'Fee item waived')}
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
                          onClick={() => change(fe, { method: 'DELETE' }, 'Ledger entry removed')}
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
