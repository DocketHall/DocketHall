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
import RequiredMark from '../../../core/RequiredMark.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { ProgramDraft } from './programForm.js';
import WordOptions from '../../../core/WordOptions.jsx';

/** Dates, capacity, fee and status. */
export default function ProgramEnrollmentFields({ form, setForm }: { form: ProgramDraft; setForm: Dispatch<SetStateAction<ProgramDraft>> }) {
  return (
    <>
      <div>
        <label htmlFor="programsmanagetab-start-date" className="muted hint-label">Start Date<RequiredMark /></label>
        <input id="programsmanagetab-start-date" type="date" required value={form.start_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, start_date: value })); }} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-end-date" className="muted hint-label">End Date</label>
        <input id="programsmanagetab-end-date" type="date" value={form.end_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, end_date: value })); }} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-registration-deadline" className="muted hint-label">Registration Deadline</label>
        <input id="programsmanagetab-registration-deadline" type="date" value={form.registration_deadline} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, registration_deadline: value })); }} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-capacity" className="muted hint-label">Capacity{!form.no_limit && <RequiredMark />}</label>
        <input id="programsmanagetab-capacity" type="number" min={1} max={10000} required={!form.no_limit} disabled={form.no_limit} value={form.no_limit ? '' : form.capacity} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, capacity: value })); }} />
        <label className="check-label">
          <input type="checkbox" checked={form.no_limit} onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, no_limit: checked })); }} />
          No limit
        </label>
      </div>
      <div>
        <label htmlFor="programsmanagetab-fee-amount" className="muted hint-label">Fee Amount</label>
        <input id="programsmanagetab-fee-amount" value={form.fee_amount} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, fee_amount: value })); }} placeholder="$25.00" aria-describedby="programsmanagetab-fee-hint" />
        <p id="programsmanagetab-fee-hint" className="field-hint">An amount, or a formula with weeks or days, such as $12 per week.</p>
      </div>
      <div>
        <label htmlFor="programsmanagetab-fee-note" className="muted hint-label">Fee Note (optional)</label>
        <input id="programsmanagetab-fee-note" maxLength={500} value={form.fee_note} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, fee_note: value })); }} placeholder="e.g. Includes a T-shirt" />
      </div>
      <div>
        <label htmlFor="programsmanagetab-status" className="muted hint-label">Status</label>
        <select id="programsmanagetab-status" value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
          <WordOptions kind="program_status" />
        </select>
      </div>
    </>
  );
}
