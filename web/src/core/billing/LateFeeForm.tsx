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
import type { Ledger } from '../componentTypes.js';
import type { BillTools } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';
import RequiredMark from '../RequiredMark.jsx';
import { BILL_TYPE_LABELS } from './constants.js';

export default function LateFeeForm({ fixedBillType, ledger, tools }: { fixedBillType: string; ledger: Ledger; tools: BillTools }) {
  const hasTypeChoice = ledger.types.length > 1;
  const {
    lateFeeType, setLateFeeType, lateFeeFlat, setLateFeeFlat, lateFeeEmails, setLateFeeEmails,
    applyingLateFees, lateFeeError, handleApplyLateFees,
  } = tools;
  return (
  <form onSubmit={handleApplyLateFees} className="row" style={fixedBillType !== 'utility' ? { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap', borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.85rem' } : { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap' }}>
    <FormError error={lateFeeError} fields={{ bill_type: 'late-fee-type', flat_fee: 'late-fee-flat' }} />
    {hasTypeChoice && (
      <div className="field narrow">
        <label htmlFor="late-fee-type">Bill Type *</label>
        <select id="late-fee-type" required value={lateFeeType} onChange={e => setLateFeeType(e.target.value)}>
          <option value="">Choose a type…</option>
          {ledger.types.map((k) => <option key={k} value={k}>{(BILL_TYPE_LABELS as Record<string, string>)[k]}</option>)}
        </select>
      </div>
    )}
    <div className="field narrow">
      <label htmlFor="late-fee-flat">Overdue Late Fee ($)<RequiredMark /></label>
      <input id="late-fee-flat" required value={lateFeeFlat} onChange={e => setLateFeeFlat(e.target.value)} />
    </div>
    <label className="icon-label pad-below">
      <input type="checkbox" checked={lateFeeEmails} onChange={e => setLateFeeEmails(e.target.checked)} />
      Email past-due notices
    </label>
    <BusyButton type="submit" className="btn sm" busy={applyingLateFees}>
      {applyingLateFees ? 'Working…' : 'Apply Late Fees to Overdue Bills'}
    </BusyButton>
  </form>
  );
}
