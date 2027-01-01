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

import { useEffect, useEffectEvent, useState } from 'react';
import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { withTold } from '../../../core/mailStatus.js';
import { centsToAmount } from '../../../core/money.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { paymentMessage } from './feeLedgerFormat.js';
import type { PermitDetail } from '../detailTypes.js';
import WordOptions from '../../../core/WordOptions.jsx';
import { PAID_BY } from '../../../core/words.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const MOVES_MONEY = ['payment', 'refund', 'escrow_deposit', 'escrow_refund'];

/** Entries that say whose work they are for. */
const HAS_CATEGORY = ['fee', 'escrow_charge'];

const BLANK = {
  entry_type: 'fee', category: 'consultant', description: '', amount_dollars: '', payment_method: 'check', reference_number: '',
  invoice_ref: '', invoice_date: '',
};

/** What is still owed toward this kind of payment, ready to be changed. */
function owedFor(type: string, { fee_summary }: PermitDetail) {
  const owed = { payment: fee_summary?.balance_due_cents, escrow_deposit: fee_summary?.escrow_due_cents }[type];
  return Number(owed || 0) > 0 ? centsToAmount(Number(owed)) : '';
}

/** Adds one fee, payment, refund, escrow movement, consultant cost or waiver to the ledger. */
export default function FeeEntryForm({ permit, paymentAsked = 0, onUpdated }: {
  permit: PermitDetail; paymentAsked?: number; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const [blank, setBlank] = useState(BLANK);
  const form = useAppForm({
    values: blank,
    record: permit.id,
    blankAfter: true,
    send: ({ invoice_ref, invoice_date, ...values }) => api<PermitDetailOut>(`/api/permits/${permit.id}/fees`, {
      method: 'POST',
      body: {
        ...values,
        category: HAS_CATEGORY.includes(values.entry_type) ? values.category : 'other',
        description: values.description.trim(),
        payment_method: MOVES_MONEY.includes(values.entry_type) ? values.payment_method : '',
        reference_number: values.entry_type === 'escrow_charge' ? '' : values.reference_number.trim(),
        ...(values.entry_type === 'escrow_charge' && { invoice_ref: invoice_ref.trim(), invoice_date }),
      },
    }),
    done: (updated, { entry_type, category, payment_method }) => {
      setBlank({ ...BLANK, entry_type, category, payment_method });
      onUpdated(updated);
      showToast(entry_type === 'payment' || entry_type === 'escrow_deposit' ? withTold(paymentMessage(permit, updated), updated) : 'Ledger entry recorded', 'ok');
    },
  });
  const feeType = useWatch({ control: form.control, name: 'entry_type' });
  const amountId = `fee-amt-${permit.id}`;

  // The blank form changes too, so that what the page filled in does not count as typing.
  const choosePayment = useEffectEvent(() => {
    const filled = { entry_type: 'payment', amount_dollars: owedFor('payment', permit) };
    form.set('entry_type', filled.entry_type);
    form.set('amount_dollars', filled.amount_dollars);
    setBlank((now) => ({ ...now, ...filled }));
  });
  useEffect(() => {
    if (!paymentAsked) return;
    choosePayment();
    document.getElementById(amountId)?.focus();
  }, [paymentAsked, amountId]);

  return (
    <Form of={form} className="row entry-form">
      {(feeType === 'refund' || feeType === 'escrow_refund') && (
        <p className="error-msg" role="note">
          This only records the refund. No money is sent back to a card. If the money was paid by card, also refund it in Stripe or your card terminal.
        </p>
      )}
      <div className="field field-grow">
        <label htmlFor={`fee-entry-type-${permit.id}`}>Entry Type</label>
        <select id={`fee-entry-type-${permit.id}`} {...form.register('entry_type', { onChange: (e) => form.set('amount_dollars', owedFor(e.target.value, permit)) })}>
          <WordOptions kind="fee_entry" only={['fee', 'payment', 'refund', 'escrow_deposit', 'escrow_charge', 'escrow_refund', 'waiver']} />
        </select>
      </div>
      {HAS_CATEGORY.includes(feeType) && (
        <div className="field field-grow">
          <label htmlFor={`fee-cat-${permit.id}`}>Category</label>
          <select id={`fee-cat-${permit.id}`} {...form.register('category')}>
            <WordOptions kind="fee_category" only={feeType === 'fee' ? undefined : ['engineer', 'planner', 'consultant', 'admin', 'other']} />
          </select>
        </div>
      )}
      <Field label="Description" className="field-wide" required>
        <input id={`fee-desc-${permit.id}`} placeholder="e.g. Application Fee, Engineering Review, Check Payment" {...form.register('description')} />
      </Field>
      <Field label="Amount ($)" className="field-short" required>
        <input id={amountId} inputMode="decimal" placeholder="0.00" {...form.register('amount_dollars')} />
      </Field>
      {MOVES_MONEY.includes(feeType) && (
        <div className="field field-grow">
          <label htmlFor={`fee-method-${permit.id}`}>Payment Method</label>
          <select id={`fee-method-${permit.id}`} {...form.register('payment_method')}>
            <WordOptions kind="payment_method" only={PAID_BY} />
          </select>
        </div>
      )}
      {feeType === 'escrow_charge' ? (
        <>
          <Field label="Invoice #">
            <input id={`fee-invoice-${permit.id}`} {...form.register('invoice_ref')} />
          </Field>
          <Field label="Invoice Date">
            <input id={`fee-invoice-date-${permit.id}`} type="date" {...form.register('invoice_date')} />
          </Field>
        </>
      ) : (
        <div className="field field-grow">
          <label htmlFor={`fee-ref-${permit.id}`}>Ref / Check #</label>
          <input id={`fee-ref-${permit.id}`} placeholder="Ref #" {...form.register('reference_number')} />
        </div>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>+ Add Fee / Entry</BusyButton>
    </Form>
  );
}
