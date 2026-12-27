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

import { readCents } from './money.js';

export const OPEN_BILL_STATUSES = ['unpaid', 'partial'];

// The server heads the PDF "Billing Receipt" only when the city has the money, and "Bill" otherwise.
const hasReceipt = (status: string) => status === 'paid' || status === 'refunded';

export const billPdfLabel = (status: string, reference: string) =>
  `PDF ${hasReceipt(status) ? 'receipt for' : 'of'} bill ${reference} (opens in new tab)`;

/** The page of this site that finds a bill, and takes payment for it. */
export const billPagePath = (reference: string) => (reference ? `/pay?ref=${encodeURIComponent(reference)}` : '/pay');

export const billDocumentTitle = (status: string, reference: string) =>
  `${hasReceipt(status) ? 'Receipt for bill' : 'Bill'} ${reference}`;

export const BILL_STATUS_LABELS: Record<string, string> = {
  unpaid: 'Unpaid',
  partial: 'Partially paid',
  paid: 'Paid',
  waived: 'Waived',
  refunded: 'Refunded & cancelled',
  rolled_over: 'Rolled over to next statement',
  certified_to_tax: 'Certified to property tax',
};

const ITEM_LABELS: Record<string, string> = {
  bill: 'Bill',
  permit: 'Permit',
  reservation: 'Facility reservation',
  program_registration: 'Program registration',
};

/** What an online payment was for, such as "Bill UTIL-1", or "Garden plot #3" for something a module sells. */
export function paidItemLabel({ item_type: type, item_id: id, reference_number: reference }: {
  item_type: string; item_id: number | string | null; reference_number?: string | null;
}) {
  const label = ITEM_LABELS[type] || type.charAt(0).toUpperCase() + type.slice(1).replace(/_/g, ' ');
  return `${label} ${reference || `#${id}`}`;
}

/** Read a stored amount such as "$1,234.50" as whole cents. */
export function amountToCents(value: unknown) {
  return readCents(value) || 0;
}

/** What is still owed on a bill, in cents. The server works it out: nothing on a bill that was paid, waived or replaced. */
export function remainingCents(bill: { balance_due: string }) {
  return amountToCents(bill.balance_due);
}
