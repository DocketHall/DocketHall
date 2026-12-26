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
import type { FormEvent } from 'react';
import { confirmAction } from '../ConfirmDialog.jsx';
import { api } from '../api.js';
import { useToast } from '../toast.jsx';
import { EMPTY_FORM } from './constants.js';
import type { Ledger } from './constants.js';
import type { BillForm, BillRecord } from '../componentTypes.js';

/** The new-bill form. Held by the page so that a half-filled bill survives a change of tab. */
export function useCreateBill({ ledger, setTab, loadBills }: {
  ledger: Ledger; setTab: (tab: string) => void; loadBills: () => unknown;
}) {
  const showToast = useToast();
  const [form, setForm] = useState<BillForm>({ ...EMPTY_FORM, bill_type: ledger.types[0] });
  const [lineItemsText, setLineItemsText] = useState('');
  const [emailNow, setEmailNow] = useState(false);
  const [saving, setSaving] = useState(false);

  const [payerFrom, setPayerFrom] = useState('');
  const openedFromBill = useRef(false);
  /** Whether the form was just opened from a bill's menu, which is gone, so the form must take focus. True once. */
  const takeFocus = () => {
    const wanted = openedFromBill.current;
    openedFromBill.current = false;
    return wanted;
  };

  /** Start a bill with the payer of an earlier one, asking first if a bill is already half typed. */
  const billAgain = async (bill: BillRecord) => {
    const fields = Object.keys(EMPTY_FORM) as (keyof typeof EMPTY_FORM)[];  // Object.keys says only string
    const started = lineItemsText.trim() || fields.some((key) => key !== 'bill_type' && form[key].trim());
    if (started && !(await confirmAction({
      title: 'Replace the bill you started?',
      message: `The new bill you were filling in will be cleared and started again with the payer of ${bill.reference_number}.`,
      confirmLabel: 'Replace it',
      danger: true,
    }))) return;
    setForm({
      ...EMPTY_FORM,
      bill_type: bill.bill_type,
      // On a citation this is its code case, which must stay tied to that citation alone.
      account_number: bill.bill_type === 'citation' ? '' : bill.account_number || '',
      payer_name: bill.payer_name || '',
      payer_email: bill.payer_email || '',
      service_address: bill.service_address || '',
      gl_account_code: bill.gl_account_code || '',
    });
    setLineItemsText('');
    setEmailNow(false);
    setCreateError(null);
    setPayerFrom(bill.reference_number);
    openedFromBill.current = true;
    setTab('create');
  };

  const [createError, setCreateError] = useState<unknown>(null);
  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setCreateError(null);
    setSaving(true);
    try {
      const line_items = lineItemsText
        .split('\n')
        .map(l => l.trim())
        .filter(Boolean)
        .map(line => {
          const idx = line.lastIndexOf(':');
          if (idx > 0) {
            return { label: line.slice(0, idx).trim(), amount: line.slice(idx + 1).trim() };
          }
          return { label: line, amount: '' };
        });
      const created = await api('/api/payments/bills', {
        method: 'POST',
        body: JSON.stringify({ ...form, line_items, ...(form.bill_type === 'utility' && { send_email: emailNow }) }),
      });
      showToast(`Created ${created.reference_number}`, 'ok');
      setForm({ ...EMPTY_FORM, bill_type: ledger.types[0] });
      setLineItemsText('');
      setEmailNow(false);
      setPayerFrom('');
      setTab('ledger');
      await loadBills();
    } catch (err) {
      setCreateError(err);
    } finally {
      setSaving(false);
    }
  };

  return { form, setForm, lineItemsText, setLineItemsText, emailNow, setEmailNow, saving, createError, handleCreate, payerFrom, billAgain, takeFocus };
}
