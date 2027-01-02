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

import { useWatch } from 'react-hook-form';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import { useAppForm } from '../../core/form.js';
import Form from '../../core/Form.jsx';
import { refresh } from '../../core/loaded.js';
import type { SpendingApprovalDetailOut } from '../../core/apiTypes/index.js';
import DecisionFields, { EMPTY_DECISION, decisionSent } from './DecisionFields.jsx';

const EMPTY = { purpose: '', vendor: '', account_code: '', code: '', ends_on: '', ...EMPTY_DECISION };

/** Adds an approval, or changes `approval`: anything but its limit, which only another decision changes. */
export default function ApprovalForm({ approval, start, onSaved }: {
  approval?: SpendingApprovalDetailOut;
  /** What a link to this form filled in. */
  start?: Partial<typeof EMPTY>;
  onSaved: (saved: SpendingApprovalDetailOut) => void;
}) {
  const form = useAppForm({
    values: approval
      ? { ...EMPTY, purpose: approval.purpose, vendor: approval.vendor, account_code: approval.account_code, code: approval.code, ends_on: approval.ends_on }
      : { ...EMPTY, ...start },
    record: approval?.id,
    blankAfter: !approval,
    send: (values, { changes, opened }) => (approval
      ? api<SpendingApprovalDetailOut>(`/api/spending/approvals/${approval.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened })
      : api<SpendingApprovalDetailOut>('/api/spending/approvals', { method: 'POST', body: JSON.stringify(decisionSent(values)) })),
    done: async (saved) => {
      onSaved(saved);
      await refresh('/api/spending');
    },
  });
  const { register } = form;
  const noLimit = useWatch({ control: form.control, name: 'no_limit' });
  return (
    <Form of={form} className="card form-stack">
      <h2>{approval ? 'Edit Details' : 'New Approval'}</h2>
      <div className="field-row">
        <Field label="What It Is For" required>
          <input maxLength={300} {...register('purpose')} />
        </Field>
        <Field label="Vendor" required>
          <input maxLength={200} {...register('vendor')} />
        </Field>
      </div>
      {!approval && <DecisionFields register={(name) => register(name)} noLimit={noLimit} dateLabel="Date Approved" limitLabel="Limit" />}
      <div className="field-row">
        <Field label="Authorization Code (optional)" hint="As the council's schedule has it, such as AUTH-GG-01.">
          <input maxLength={50} {...register('code')} />
        </Field>
        <Field label="Account Code (optional)">
          <input maxLength={100} {...register('account_code')} />
        </Field>
        <Field label="Last Day (optional)" hint="After it, adding an invoice asks for a reason.">
          <input type="date" {...register('ends_on')} />
        </Field>
      </div>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{approval ? 'Save Details' : 'Save Approval'}</BusyButton>
      </div>
    </Form>
  );
}
