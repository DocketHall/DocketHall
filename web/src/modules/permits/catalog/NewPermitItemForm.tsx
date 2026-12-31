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

import { useState } from 'react';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useAppForm } from '../../../core/form.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { StaffPermitUseOut } from '../../../core/apiTypes/index.js';

const BLANK = { name: '', fee_amount: '', fee_note: '', gl_account_code: '', requires_coi: true, requires_plans: false, requires_survey: false };

export default function NewPermitItemForm({ permitTypeId, sortOrder }: { permitTypeId: number; sortOrder: number }) {
  // The next item usually asks for the same documents as the one before it.
  const [blank, setBlank] = useState(BLANK);
  const form = useAppForm({
    values: blank,
    blankAfter: true,
    send: ({ name, fee_amount, fee_note, gl_account_code, ...requires }) => api<StaffPermitUseOut>('/api/permits/admin/uses', {
      method: 'POST',
      body: JSON.stringify({
        permit_type_id: permitTypeId, name: name.trim(), fee_amount: fee_amount.trim(), fee_note: fee_note.trim(),
        gl_account_code: gl_account_code.trim(), ...requires, sort_order: sortOrder,
      }),
    }),
    done: (_, { requires_coi, requires_plans, requires_survey }) => {
      setBlank({ ...BLANK, requires_coi, requires_plans, requires_survey });
      return refresh('/api/permits');
    },
  });
  return (
    <Form of={form} className="row divided">
      <label className="labelled-field">
        <span>New Item Name</span>
        <input
          placeholder="e.g. Deck or porch"
          {...form.register('name')}
        />
      </label>
      <label className="labelled-field">
        <span>Fee</span>
        <input
          placeholder="e.g. $75"
          {...form.register('fee_amount')}
        />
      </label>
      <label className="labelled-field">
        <span>Fee note (optional)</span>
        <input
          placeholder="e.g. Varies by size"
          {...form.register('fee_note')}
        />
      </label>
      <label className="labelled-field">
        <span>GL Code (optional)</span>
        <input
          {...form.register('gl_account_code')}
        />
      </label>
      <label className="check-label">
        <input type="checkbox" {...form.register('requires_coi')} />
        COI
      </label>
      <label className="check-label">
        <input type="checkbox" {...form.register('requires_plans')} />
        Plans
      </label>
      <label className="check-label">
        <input type="checkbox" {...form.register('requires_survey')} />
        Survey
      </label>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Adding…' : 'Add Item'}</BusyButton>
    </Form>
  );
}
