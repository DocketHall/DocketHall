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

import React, { useEffect, useRef } from 'react';
import { useWatch } from 'react-hook-form';
import RequiredMark from '../RequiredMark.jsx';
import Field from '../Field.jsx';
import type { Ledger } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import { todayIso } from '../api.js';
import Form from '../Form.jsx';
import BillPayerFields from './BillPayerFields.jsx';
import { TYPE_CHOICES } from './constants.js';
import type { useCreateBill } from './useCreateBill.js';

export default function CreateBillTab({ fixedBillType, ledger, draft }: { fixedBillType: string; ledger: Ledger; draft: Pick<ReturnType<typeof useCreateBill>, 'form' | 'payerFrom' | 'takeFocus'> }) {
  const hasTypeChoice = ledger.types.length > 1;
  const { form, payerFrom, takeFocus } = draft;
  const [billType, payerEmail] = useWatch({ control: form.control, name: ['bill_type', 'payer_email'] });
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (takeFocus()) headingRef.current?.focus(); });
  return (
      <div className="card">
        <h2 ref={headingRef} tabIndex={-1} className="flush-top">{ledger.create}</h2>
        {payerFrom && <p>The payer&rsquo;s details are copied from {payerFrom}. Check them, then enter the amount.</p>}
        <Form of={form} fields={{ label: 'bill-lines', amount: 'bill-lines' }}>
          <div className="row gap-below">
            {hasTypeChoice && (
            <Field label="Type" className="field-sm" required>
              <select id="bill-type" {...form.register('bill_type')}>
                {ledger.types.map((k) => <option key={k} value={k}>{(TYPE_CHOICES as Record<string, string>)[k]}</option>)}
              </select>
            </Field>
            )}
            <div className="field field-sm">
              <label htmlFor="bill-ref">{fixedBillType === 'citation' ? 'Citation # (optional)' : 'Reference # (optional)'}</label>
              <input id="bill-ref" placeholder="Auto-generated if blank" {...form.register('reference_number')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="bill-acct">Account # (optional)</label>
              <input id="bill-acct" placeholder="e.g. ACCT-1042" {...form.register('account_number')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="bill-gl">GL Account Code</label>
              <input id="bill-gl" placeholder="e.g. 601-43200" {...form.register('gl_account_code')} />
            </div>
          </div>
          {fixedBillType === 'citation' && <p className="field-hint">Give the payer&rsquo;s name or the property address.</p>}
          <div className="row gap-below">
            <Field label="Total Amount Due" className="field-sm" required>
              <input id="bill-amt" placeholder="e.g. $65.00" {...form.register('amount_due')} />
            </Field>
            <div className="field field-sm">
              <label htmlFor="bill-due">Due Date</label>
              <input id="bill-due" type="date" min={todayIso()} {...form.register('due_date')} />
            </div>
            <div className="field field-main">
              <label htmlFor="bill-desc">Description{fixedBillType === 'citation' && <RequiredMark />}</label>
              <input id="bill-desc" required={fixedBillType === 'citation'} placeholder={ledger.description} {...form.register('description')} />
            </div>
          </div>
        <BillPayerFields form={form} />
          <div className="field gap-below">
            <label htmlFor="bill-lines">Line Items (optional)</label>
            <p id="bill-lines-hint" className="field-hint">One per line, as <code>Label: $Amount</code>. They must add up to the total.</p>
            <textarea
              id="bill-lines"
              aria-describedby="bill-lines-hint"
              rows={2}
              placeholder={ledger.lines}
              {...form.register('line_items')}
            />
          </div>
          {payerEmail.trim() && (
            <p className="field-hint">
              {billType === 'utility' ? 'Saving emails nobody: you release a utility bill later.' : `Saving emails the bill to ${payerEmail.trim()}, if outgoing email is set up.`}
            </p>
          )}
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving…' : ledger.create}
          </BusyButton>
        </Form>
      </div>
  );
}
