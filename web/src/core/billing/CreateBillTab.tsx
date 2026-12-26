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
import type { BillDraft, Ledger } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import { todayIso } from '../api.js';
import FormError from '../FormError.jsx';
import BillPayerFields from './BillPayerFields.jsx';
import { TYPE_CHOICES } from './constants.js';

export default function CreateBillTab({ fixedBillType, ledger, draft }: { fixedBillType: string; ledger: Ledger; draft: BillDraft }) {
  const hasTypeChoice = ledger.types.length > 1;
  const { form, setForm, lineItemsText, setLineItemsText, emailNow, setEmailNow, saving, createError, handleCreate, payerFrom, takeFocus } = draft;
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (takeFocus()) headingRef.current?.focus(); });
  return (
      <div className="card">
        <h2 ref={headingRef} tabIndex={-1} className="flush-top">{ledger.create}</h2>
        {payerFrom && <p>The payer&rsquo;s details are copied from {payerFrom}. Check them, then enter the amount.</p>}
        <form onSubmit={handleCreate}>
          <FormError error={createError} fields={{ bill_type: 'bill-type', reference_number: 'bill-ref', account_number: 'bill-acct', gl_account_code: 'bill-gl', amount_due: 'bill-amt', due_date: 'bill-due', description: 'bill-desc', payer_name: 'bill-name', payer_email: 'bill-email', service_address: 'bill-addr', line_items: 'bill-lines', label: 'bill-lines', amount: 'bill-lines' }} />
          <div className="row gap-below">
            {hasTypeChoice && (
            <div className="field field-sm">
              <label htmlFor="bill-type">Type *</label>
              <select aria-required="true" id="bill-type" value={form.bill_type} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, bill_type: value })); }}>
                {ledger.types.map((k) => <option key={k} value={k}>{(TYPE_CHOICES as Record<string, string>)[k]}</option>)}
              </select>
            </div>
            )}
            <div className="field field-sm">
              <label htmlFor="bill-ref">{fixedBillType === 'citation' ? 'Citation # (optional)' : 'Reference # (optional)'}</label>
              <input id="bill-ref" placeholder="Auto-generated if blank" value={form.reference_number} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, reference_number: value })); }} />
            </div>
            <div className="field field-sm">
              <label htmlFor="bill-acct">Account # (optional)</label>
              <input id="bill-acct" placeholder="e.g. ACCT-1042" value={form.account_number} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, account_number: value })); }} />
            </div>
            <div className="field field-sm">
              <label htmlFor="bill-gl">GL Account Code</label>
              <input id="bill-gl" placeholder="e.g. 601-43200" value={form.gl_account_code} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, gl_account_code: value })); }} />
            </div>
          </div>
          {fixedBillType === 'citation' && <p className="field-hint">Give the payer&rsquo;s name or the property address.</p>}
          <div className="row gap-below">
            <div className="field field-sm">
              <label htmlFor="bill-amt">Total Amount Due *</label>
              <input id="bill-amt" required placeholder="e.g. $65.00" value={form.amount_due} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, amount_due: value })); }} />
            </div>
            <div className="field field-sm">
              <label htmlFor="bill-due">Due Date</label>
              <input id="bill-due" type="date" min={fixedBillType === 'citation' ? todayIso() : undefined} value={form.due_date} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, due_date: value })); }} />
            </div>
            <div className="field field-main">
              <label htmlFor="bill-desc">{fixedBillType === 'citation' ? 'Description *' : 'Description'}</label>
              <input id="bill-desc" required={fixedBillType === 'citation'} placeholder={ledger.description} value={form.description} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, description: value })); }} />
            </div>
          </div>
        <BillPayerFields form={form} setForm={setForm} />
          <div className="field gap-below">
            <label htmlFor="bill-lines">Line Items (optional)</label>
            <p id="bill-lines-hint" className="field-hint">One per line, as <code>Label: $Amount</code></p>
            <textarea
              id="bill-lines"
              aria-describedby="bill-lines-hint"
              rows={2}
              placeholder={ledger.lines}
              value={lineItemsText}
              onChange={e => setLineItemsText(e.target.value)}
            />
          </div>
          {form.bill_type === 'utility' && (
            <div className="gap-below">
              <label className="check-option">
                <input type="checkbox" checked={emailNow} aria-describedby="bill-email-now-hint" onChange={(e) => setEmailNow(e.target.checked)} />{' '}
                Email this statement to the customer now
              </label>
              <p id="bill-email-now-hint" className="field-hint">Otherwise nobody is emailed until you select Email Resident beside the bill on the Meter Reader &amp; Billing screen.</p>
            </div>
          )}
          <BusyButton type="submit" className="btn primary" busy={saving}>
            {saving ? 'Saving…' : ledger.create}
          </BusyButton>
        </form>
      </div>
  );
}
