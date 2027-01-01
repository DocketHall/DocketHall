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

import { api } from '../api.js';
import { refresh } from '../loaded.js';
import { withTold } from '../mailStatus.js';
import { useToast } from '../toast.jsx';
import type { BillRecord } from '../componentTypes.js';

/** Reopen, mark paid, waive and delete. The server asks before each of them. */
export function useBillActions() {
  const showToast = useToast();

  const act = async (path: string, options: object, done: (saved: BillRecord) => string, failed: string) => {
    try {
      showToast(done(await api<BillRecord>(`/api/payments/bills/${path}`, options)), 'ok');
      await refresh('/api/payments');
    } catch (err) {
      showToast((err as Error).message || failed, 'error');
    }
  };

  const handleReopen = (bill: BillRecord) => act(
    `${bill.id}/reopen`, { method: 'POST' }, () => `${bill.reference_number} reopened`, 'Failed to reopen bill',
  );

  const handleSetStatus = (bill: BillRecord, payment_status: string) => act(
    `${bill.id}`,
    {
      method: 'PATCH',
      body: { payment_status, ...(payment_status === 'paid' ? { payment_method: 'cash_or_check' } : {}) },
    },
    (saved) => withTold(`${bill.reference_number} marked ${payment_status}`, saved),
    'Failed to update status',
  );

  const handleDelete = (bill: BillRecord) => act(
    `${bill.id}`, { method: 'DELETE' }, () => `Deleted ${bill.reference_number}`, 'Failed to delete bill',
  );

  return { handleReopen, handleSetStatus, handleDelete };
}
