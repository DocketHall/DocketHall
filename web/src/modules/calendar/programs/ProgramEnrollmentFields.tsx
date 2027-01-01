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
import { useWatch } from 'react-hook-form';
import RequiredMark from '../../../core/RequiredMark.jsx';
import type { AppForm } from '../../../core/form.js';
import type { ProgramDraft } from './programForm.js';
import WordOptions from '../../../core/WordOptions.jsx';

/** Dates, capacity, fee and status. */
export default function ProgramEnrollmentFields({ form }: { form: AppForm<ProgramDraft> }) {
  const [noLimit, capacity] = useWatch({ control: form.control, name: ['no_limit', 'capacity'] });
  return (
    <>
      <div>
        <label htmlFor="programsmanagetab-start-date" className="muted hint-label">Start Date<RequiredMark /></label>
        <input id="programsmanagetab-start-date" type="date" required {...form.register('start_date')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-end-date" className="muted hint-label">End Date</label>
        <input id="programsmanagetab-end-date" type="date" {...form.register('end_date')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-registration-deadline" className="muted hint-label">Registration Deadline</label>
        <input id="programsmanagetab-registration-deadline" type="date" {...form.register('registration_deadline')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-capacity" className="muted hint-label">Capacity{!noLimit && <RequiredMark />}</label>
        <input id="programsmanagetab-capacity" type="number" min={1} max={10000} name="capacity" required={!noLimit} disabled={noLimit} value={noLimit ? '' : capacity} onChange={(e) => form.set('capacity', e.target.value)} />
        <label className="check-label">
          <input type="checkbox" {...form.register('no_limit')} />
          No limit
        </label>
      </div>
      <div>
        <label htmlFor="programsmanagetab-fee-amount" className="muted hint-label">Fee Amount</label>
        <input id="programsmanagetab-fee-amount" placeholder="$25.00" aria-describedby="programsmanagetab-fee-hint" {...form.register('fee_amount')} />
        <p id="programsmanagetab-fee-hint" className="field-hint">An amount, or a formula with weeks or days, such as $12 per week.</p>
      </div>
      <div>
        <label htmlFor="programsmanagetab-fee-note" className="muted hint-label">Fee Note (optional)</label>
        <input id="programsmanagetab-fee-note" maxLength={500} placeholder="e.g. Includes a T-shirt" {...form.register('fee_note')} />
      </div>
      <div>
        <label htmlFor="programsmanagetab-status" className="muted hint-label">Status</label>
        <select id="programsmanagetab-status" {...form.register('status')}>
          <WordOptions kind="program_status" />
        </select>
      </div>
    </>
  );
}
