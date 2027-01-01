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

import React from 'react';
import Field from '../Field.jsx';
import type { Ledger } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import Form from '../Form.jsx';
import WordOptions from '../WordOptions.jsx';
import { api } from '../api.js';
import { useAppForm } from '../form.js';
import { refresh } from '../loaded.js';
import { useToast } from '../toast.jsx';
import { counted, inWords } from '../words.js';
import type { LateFeesOut } from '../apiTypes/index.js';

export default function LateFeeForm({ fixedBillType, ledger, within }: { fixedBillType: string; ledger: Ledger; within: string }) {
  const showToast = useToast();
  const hasTypeChoice = ledger.types.length > 1;
  const form = useAppForm({
    values: { bill_type: hasTypeChoice ? '' : ledger.types.join(','), flat_fee: '10.00', send_emails: false },
    within,
    send: (body) => api<LateFeesOut>('/api/payments/bills/apply-late-fees', { method: 'POST', body }),
    done: async (res, { bill_type }) => {
      showToast(
        res.applied
          ? `Applied late fees to ${counted(res.applied, 'overdue bill')} (${res.emailed} emailed)`
          : `No overdue bills of type "${inWords('bill_type', bill_type)}" need a late fee${res.left_out ? `. ${res.left_out}` : ''}`,
        'ok',
      );
      await refresh('/api/payments');
    },
  });
  return (
  <Form of={form} className="row" style={fixedBillType !== 'utility' ? { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap', borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.85rem' } : { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap' }}>
    {hasTypeChoice && (
      <Field label="Bill Type" className="narrow" required>
        <select id="late-fee-type" {...form.register('bill_type')}>
          <option value="">Choose a type…</option>
          <WordOptions kind="bill_type" only={ledger.types} />
        </select>
      </Field>
    )}
    <Field label="Overdue Late Fee ($)" className="narrow" required>
      <input id="late-fee-flat" {...form.register('flat_fee')} />
    </Field>
    <label className="icon-label pad-below">
      <input type="checkbox" {...form.register('send_emails')} />
      Email past-due notices
    </label>
    <BusyButton type="submit" className="btn sm" busy={form.busy}>
      {form.busy ? 'Working…' : 'Apply Late Fees to Overdue Bills'}
    </BusyButton>
  </Form>
  );
}
