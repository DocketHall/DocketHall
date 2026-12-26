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

import { api } from './api.js';
import type { ApiError } from './api.js';
import { confirmAction } from './ConfirmDialog.jsx';

export const OPEN_BILL_STATUSES = ['unpaid', 'partial'];

// The server heads the PDF "Billing Receipt" only when the city has the money, and "Bill" otherwise.
const hasReceipt = (status: string) => status === 'paid' || status === 'refunded';

export const billPdfLabel = (status: string, reference: string) =>
  `PDF ${hasReceipt(status) ? 'receipt for' : 'of'} bill ${reference} (opens in new tab)`;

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

type BillAmounts = { payment_status: string; amount_due?: string | null; amount_paid?: string | null };

/** Whether money is still to be paid on a bill. An open statement can total $0.00. */
export const isOwed = (bill: BillAmounts) => OPEN_BILL_STATUSES.includes(bill.payment_status) && remainingCents(bill) > 0;

/** The status shown for a bill. A status with no label of its own is shown as it is. */
export const billStatusLabel = (bill: BillAmounts) => (
  bill.payment_status === 'unpaid' && remainingCents(bill) === 0 ? 'Nothing due' : BILL_STATUS_LABELS[bill.payment_status] || bill.payment_status
);

/** What an online payment was for, such as "Bill UTIL-1", or "Garden plot #3" for something a module sells. */
export function paidItemLabel({ item_type: type, item_id: id, reference_number: reference }: {
  item_type: string; item_id: number | string | null; reference_number?: string | null;
}) {
  const label = ITEM_LABELS[type] || type.charAt(0).toUpperCase() + type.slice(1).replace(/_/g, ' ');
  return `${label} ${reference || `#${id}`}`;
}

/** Read a stored amount such as "$1,234.50" as whole cents. */
export function amountToCents(value: unknown) {
  const m = String(value ?? '').replace(/,/g, '').match(/(\d+)(?:\.(\d{1,2}))?/);
  return m ? Number(m[1]) * 100 + Number((m[2] || '').padEnd(2, '0')) : 0;
}

/** Format cents as "1234.50", the form used in amount fields. */
export function centsToAmount(cents: number) {
  return (cents / 100).toFixed(2);
}

/** What is still owed on a bill, in cents. */
export function remainingCents(bill: { amount_due?: string | null; amount_paid?: string | null } | null | undefined) {
  return Math.max(0, amountToCents(bill?.amount_due) - amountToCents(bill?.amount_paid));
}

/**
 * Ask before leaving for the online payment page. Resolves false if the payer decides not to go.
 * @param item What is being paid for, such as "Citation CIT-1"
 * @param amount Such as "$60.00"
 */
export function confirmPayment(item: string, amount: string) {
  return confirmAction({
    title: 'Go to the payment page?',
    message: `You are about to pay ${amount} for ${item}. You enter your card on the next page.`,
    confirmLabel: 'Continue to payment',
    danger: false,
  });
}

/**
 * POST a payment, asking first when the server says it is more than the bill needs.
 * Resolves false if staff decide not to record the overpayment, and otherwise what the server answered.
 */
export async function postPayment<T = unknown>(path: string, payload: object): Promise<T | true | false> {
  const send = async (extra: object) => ((await api(path, { method: 'POST', body: JSON.stringify({ ...payload, ...extra }) })) ?? true) as T | true;
  try {
    return await send({});
  } catch (caught) {
    const err = caught as ApiError;  // what api() throws
    if (err?.status !== 409 || !/more than .* still owed/i.test(err.message || '')) throw err;
    const ok = await confirmAction({
      title: 'Record an overpayment?',
      message: err.message,
      confirmLabel: 'Record overpayment',
      danger: false,
    });
    if (!ok) return false;
    return await send({ allow_overpayment: true });
  }
}
