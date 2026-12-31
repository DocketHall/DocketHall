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
import Field from '../../../core/Field.jsx';
import type { Dispatch, SetStateAction } from 'react';

/** The new facility as typed. */
export interface FacilityDraft {
  name: string;
  daily_fee: string;
  hourly_fee: string;
  hour_rounding: string;
  deposit_amount: string;
  capacity: string;
  description: string;
  rules: string;
}

/** What part of an hour costs. */
export function HourRoundingOptions() {
  return (
    <>
      <option value="exact">Charge for that part</option>
      <option value="up">Charge a whole hour</option>
    </>
  );
}

export default function FacilityFields({ form, setForm }: { form: FacilityDraft; setForm: Dispatch<SetStateAction<FacilityDraft>> }) {
  return (
    <>
      <div className="row">
        <Field label="Facility Name" className="field-main" required>
          <input id="calendarprefspage-facility-name" placeholder="e.g. Park Pavilion, Fire Hall" value={form.name} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, name: value })); }} />
        </Field>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-daily-fee">Daily Fee</label>
          <input id="calendarprefspage-daily-fee" placeholder="$75.00" value={form.daily_fee} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, daily_fee: value })); }} />
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-hourly-fee-opt">Hourly Fee (opt.)</label>
          <input id="calendarprefspage-hourly-fee-opt" placeholder="$150 + $100 per hour" aria-describedby="calendarprefspage-hourly-fee-hint" value={form.hourly_fee} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, hourly_fee: value })); }} />
          <p id="calendarprefspage-hourly-fee-hint" className="field-hint">An amount for each hour, or a formula such as $150 + $100 per hour.</p>
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-hour-rounding">Part of an Hour</label>
          <select id="calendarprefspage-hour-rounding" value={form.hour_rounding} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, hour_rounding: value })); }}>
            <HourRoundingOptions />
          </select>
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-deposit-opt">Deposit (opt.)</label>
          <input id="calendarprefspage-deposit-opt" placeholder="$100.00" value={form.deposit_amount} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, deposit_amount: value })); }} />
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-capacity-optional">Capacity (optional)</label>
          <input id="calendarprefspage-capacity-optional" inputMode="numeric" placeholder="e.g. 60" value={form.capacity} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, capacity: value })); }} />
        </div>
      </div>
      <div className="row">
        <div className="field field-lg">
          <label htmlFor="calendarprefspage-description">Description</label>
          <input id="calendarprefspage-description" placeholder="Brief description shown on Public Portal" value={form.description} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, description: value })); }} />
        </div>
        <div className="field field-lg">
          <label htmlFor="calendarprefspage-rental-rules-notes">Rental Rules / Notes</label>
          <input id="calendarprefspage-rental-rules-notes" placeholder="e.g. Key pickup at City Hall" value={form.rules} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, rules: value })); }} />
        </div>
      </div>
    </>
  );
}
