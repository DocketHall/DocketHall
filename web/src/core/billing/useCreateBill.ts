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

import { useRef, useState } from 'react';
import { confirmAction } from '../ConfirmDialog.jsx';
import { api } from '../api.js';
import { useAppForm } from '../form.js';
import type { AppForm } from '../form.js';
import { refresh } from '../loaded.js';
import { useToast } from '../toast.jsx';
import { EMPTY_FORM } from './constants.js';
import type { Ledger } from './constants.js';
import { withTold } from '../mailStatus.js';
import type { BillRecord } from '../componentTypes.js';
import type { BillOut } from '../apiTypes/index.js';

/** The fields of a new bill. The line items are the text as it was typed, one to a line. */
const NO_BILL = { ...EMPTY_FORM, line_items: '' };

export type BillForm = AppForm<typeof NO_BILL>;

function readLineItems(text: string) {
  return text.split('\n').map((line) => line.trim()).filter(Boolean).map((line) => {
    const colon = line.lastIndexOf(':');
    return colon > 0
      ? { label: line.slice(0, colon).trim(), amount: line.slice(colon + 1).trim() }
      : { label: line, amount: '' };
  });
}

/** The new-bill form. Held by the page so that a half-filled bill survives a change of tab. */
export function useCreateBill({ ledger, within, setTab }: {
  ledger: Ledger; within: string; setTab: (tab: string) => void;
}) {
  const showToast = useToast();
  /** What the form starts with, and the bill whose payer that is. */
  const [start, setStart] = useState<{ number: number; payerFrom: string; values: typeof NO_BILL }>({
    number: 0, payerFrom: '', values: { ...NO_BILL, bill_type: ledger.types[0] },
  });
  const startWith = (values: Partial<typeof NO_BILL>, payerFrom = '') => (
    setStart(({ number }) => ({ number: number + 1, payerFrom, values: { ...NO_BILL, bill_type: ledger.types[0], ...values } }))
  );
  const form = useAppForm({
    values: start.values,
    record: start.number,
    within,
    send: (values) => api<BillOut>('/api/payments/bills', {
      method: 'POST', body: JSON.stringify({ ...values, line_items: readLineItems(values.line_items) }),
    }),
    done: async (created) => {
      showToast(withTold(`Created ${created.reference_number}`, created), 'ok');
      startWith({});
      setTab('ledger');
      await refresh('/api/payments');
    },
  });

  const openedFromBill = useRef(false);
  /** Whether the form was just opened from a bill's menu, which is gone, so the form must take focus. True once. */
  const takeFocus = () => {
    const wanted = openedFromBill.current;
    openedFromBill.current = false;
    return wanted;
  };

  /** Start a bill with the payer of an earlier one, asking first if a bill is already half typed. */
  const billAgain = async (bill: BillRecord) => {
    const started = Object.entries(form.getValues()).some(([name, text]) => name !== 'bill_type' && text.trim());
    if (started && !(await confirmAction({
      title: 'Replace the bill you started?',
      message: `The new bill you were filling in will be cleared and started again with the payer of ${bill.reference_number}.`,
      confirmLabel: 'Replace it',
      danger: true,
    }))) return;
    startWith({
      bill_type: bill.bill_type,
      // On a citation this is its code case, which must stay tied to that citation alone.
      account_number: bill.bill_type === 'citation' ? '' : bill.account_number || '',
      payer_name: bill.payer_name || '',
      payer_email: bill.payer_email || '',
      service_address: bill.service_address || '',
      gl_account_code: bill.gl_account_code || '',
    }, bill.reference_number);
    openedFromBill.current = true;
    setTab('create');
  };

  return { form, payerFrom: start.payerFrom, billAgain, takeFocus };
}
