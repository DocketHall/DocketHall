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

import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { withTold } from '../../../core/mailStatus.js';
import { centsToAmount } from '../../../core/money.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import WordOptions from '../../../core/WordOptions.jsx';
import { PAID_BY } from '../../../core/words.js';
import { paymentMessage } from './feeLedgerFormat.js';
import type { FeeEntry, PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** Asks what was paid toward one fee, and how. A smaller amount leaves the rest owing. */
export default function MarkPaidForm({ permit, fee, onUpdated, onClose }: {
  permit: PermitDetail; fee: FeeEntry; onUpdated: (permit: PermitDetail) => void; onClose: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: { amount_paid_dollars: centsToAmount(Number(fee.owed_cents)), payment_method: 'check', reference_number: '' },
    record: fee.id,
    send: (values) => api<PermitDetailOut>(`/api/permits/${permit.id}/fees/${fee.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status: 'paid', ...values, reference_number: values.reference_number.trim() }),
    }),
    done: (updated) => {
      onClose();
      onUpdated(updated);
      showToast(withTold(paymentMessage(permit, updated), updated), 'ok');
    },
  });

  return (
    <Form of={form} noValidate className="row inline-row">
      <label className="field field-short">
        <span>Amount Paid ($)</span>
        <input inputMode="decimal" {...form.register('amount_paid_dollars')} />
      </label>
      <label className="field field-grow">
        <span>How It Was Paid</span>
        <select {...form.register('payment_method')}>
          <WordOptions kind="payment_method" only={PAID_BY} />
        </select>
      </label>
      <label className="field field-grow">
        <span>Reference Number</span>
        <input placeholder="Check or receipt #" {...form.register('reference_number')} />
      </label>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Record Payment</BusyButton>
      <button type="button" className="btn sm" aria-label={`Cancel paying fee ${fee.description}`} onClick={onClose}>Cancel</button>
    </Form>
  );
}
