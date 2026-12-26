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

import { confirmAction, useConfirmDialog } from '../ConfirmDialog.jsx';
import { api } from '../api.js';
import { remainingCents } from '../billPayments.js';
import { formatCents } from '../money.js';
import { useToast } from '../toast.jsx';
import type { BillRecord } from '../componentTypes.js';

/** Reopen, mark paid, waive and delete. */
export function useBillActions(loadBills: () => unknown) {
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();

  const handleReopen = async (bill: BillRecord) => {
    const reason = await askConfirm({
      title: `Reopen ${bill.reference_number}?`,
      message: bill.payment_status === 'paid'
        ? 'The last payment recorded by staff will be voided and the bill will be owed again.'
        : 'The bill will be owed again.',
      promptLabel: 'Reason (required)',
      confirmLabel: 'Reopen bill',
    });
    if (reason === null) return;
    if (!reason.trim()) {
      showToast('Enter a reason to reopen a bill', 'error');
      return;
    }
    try {
      await api(`/api/payments/bills/${bill.id}/reopen`, { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) });
      showToast(`${bill.reference_number} reopened`, 'ok');
      await loadBills();
    } catch (err) {
      showToast((err as Error).message || 'Failed to reopen bill', 'error');
    }
  };

  const handleSetStatus = async (bill: BillRecord, payment_status: string) => {
    const owed = `${formatCents(remainingCents(bill))}`;
    const ok = await confirmAction(payment_status === 'paid'
      ? {
        title: 'Mark as paid?',
        message: `Record a cash or check payment of ${owed} and mark ${bill.reference_number} paid?`,
        confirmLabel: 'Mark paid',
        danger: false,
      }
      : {
        title: 'Waive this bill?',
        message: `Waive ${bill.reference_number}? The ${owed} balance will no longer be owed.${bill.payer_email && !bill.notice_held ? ` ${bill.payer_email} will be emailed about it.` : ''}`,
        confirmLabel: 'Waive bill',
        danger: true,
      });
    if (!ok) return;
    try {
      await api(`/api/payments/bills/${bill.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          payment_status,
          ...(payment_status === 'paid' ? { payment_method: 'cash_or_check' } : {}),
        }),
      });
      showToast(`${bill.reference_number} marked ${payment_status}`, 'ok');
      await loadBills();
    } catch (err) {
      showToast((err as Error).message || 'Failed to update status', 'error');
    }
  };

  const handleDelete = async (bill: BillRecord) => {
    if (!(await confirmAction({ title: `Delete ${bill.reference_number}?`, message: 'The bill and its payment history will be deleted. This cannot be undone.', confirmLabel: 'Delete bill', danger: true }))) return;
    try {
      await api(`/api/payments/bills/${bill.id}`, { method: 'DELETE' });
      showToast(`Deleted ${bill.reference_number}`, 'ok');
      await loadBills();
    } catch (err) {
      showToast((err as Error).message || 'Failed to delete bill', 'error');
    }
  };

  return { confirmDialog, handleReopen, handleSetStatus, handleDelete };
}
