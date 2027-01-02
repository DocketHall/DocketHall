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

import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import { useAppForm } from '../../core/form.js';
import Form from '../../core/Form.jsx';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { SpendingApprovalDetailOut } from '../../core/apiTypes/index.js';

const EMPTY = { number: '', invoiced_on: '', amount: '', note: '', permit_number: '' };

/** Adds an invoice. The server asks when it goes past the limit or the last day. */
export default function InvoiceForm({ approvalId }: { approvalId: number }) {
  const showToast = useToast();
  const form = useAppForm({
    values: EMPTY,
    blankAfter: true,
    send: (values) => api<SpendingApprovalDetailOut>(`/api/spending/approvals/${approvalId}/invoices`, { method: 'POST', body: JSON.stringify(values) }),
    done: async () => {
      showToast('Invoice added', 'ok');
      await refresh('/api/spending');
    },
  });
  const { register } = form;
  return (
    <Form of={form} className="form-stack">
      <h3>Add an Invoice</h3>
      <div className="field-row">
        <Field label="Invoice Number" required>
          <input maxLength={100} {...register('number')} />
        </Field>
        <Field label="Invoice Date" required>
          <input type="date" {...register('invoiced_on')} />
        </Field>
        <Field label="Amount" required>
          <input inputMode="decimal" maxLength={32} placeholder="$250.00" {...register('amount')} />
        </Field>
      </div>
      <div className="field-row">
        <Field label="Note (optional)">
          <input maxLength={1000} {...register('note')} />
        </Field>
        <Field label="Permit Number (optional)" hint="If a permit's escrow pays this back. Charge the escrow on the permit itself.">
          <input maxLength={100} {...register('permit_number')} />
        </Field>
      </div>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>Add Invoice</BusyButton>
      </div>
    </Form>
  );
}
