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
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import type { ReservationFacilityOut } from '../../../core/apiTypes/index.js';

const EMPTY_FACILITY = { name: '', daily_fee: '$75.00', hourly_fee: '', hour_rounding: 'exact', deposit_amount: '', capacity: '', description: '', rules: '', agreement: '' };

/** What part of an hour costs. */
export function HourRoundingOptions() {
  return (
    <>
      <option value="exact">Charge for that part</option>
      <option value="up">Charge a whole hour</option>
    </>
  );
}

/** The box for the words a renter must accept. */
export function AgreementField({ input }: { input: object }) {
  return (
    <Field label="Rental Agreement (optional)" hint="Renters must read and accept this text before they can send a request. Each request keeps the text that was accepted.">
      <textarea rows={6} maxLength={50000} {...input} />
    </Field>
  );
}

/** `count` is how many facilities there are: the new one goes after them. */
export default function FacilityAddForm({ count }: { count: number }) {
  const showToast = useToast();
  const form = useAppForm({
    values: EMPTY_FACILITY,
    blankAfter: true,
    send: (values) => api<ReservationFacilityOut>('/api/calendar/facilities', {
      method: 'POST',
      body: JSON.stringify({ ...values, sort_order: count + 1 }),
    }),
    done: async () => {
      showToast('Facility added', 'ok');
      await refresh('/api/calendar');
    },
  });
  return (
    <Form of={form} className="stack gap-below">
      <div className="row">
        <Field label="Facility Name" className="field-main" required>
          <input id="calendarprefspage-facility-name" placeholder="e.g. Park Pavilion, Fire Hall" {...form.register('name')} />
        </Field>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-daily-fee">Daily Fee</label>
          <input id="calendarprefspage-daily-fee" placeholder="$75.00" {...form.register('daily_fee')} />
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-hourly-fee-opt">Hourly Fee (opt.)</label>
          <input id="calendarprefspage-hourly-fee-opt" placeholder="$150 + $100 per hour" aria-describedby="calendarprefspage-hourly-fee-hint" {...form.register('hourly_fee')} />
          <p id="calendarprefspage-hourly-fee-hint" className="field-hint">An amount for each hour, or a formula such as $150 + $100 per hour.</p>
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-hour-rounding">Part of an Hour</label>
          <select id="calendarprefspage-hour-rounding" {...form.register('hour_rounding')}><HourRoundingOptions /></select>
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-deposit-opt">Deposit (opt.)</label>
          <input id="calendarprefspage-deposit-opt" placeholder="$100.00" {...form.register('deposit_amount')} />
        </div>
        <div className="field min-xs">
          <label htmlFor="calendarprefspage-capacity-optional">Capacity (optional)</label>
          <input id="calendarprefspage-capacity-optional" inputMode="numeric" placeholder="e.g. 60" {...form.register('capacity')} />
        </div>
      </div>
      <div className="row">
        <div className="field field-lg">
          <label htmlFor="calendarprefspage-description">Description</label>
          <input id="calendarprefspage-description" placeholder="Brief description shown on Public Portal" {...form.register('description')} />
        </div>
        <div className="field field-lg">
          <label htmlFor="calendarprefspage-rental-rules-notes">Rental Rules / Notes</label>
          <input id="calendarprefspage-rental-rules-notes" placeholder="e.g. Key pickup at City Hall" {...form.register('rules')} />
        </div>
      </div>
      <AgreementField input={form.register('agreement')} />
      <div>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Add Reservable Facility</BusyButton>
      </div>
    </Form>
  );
}
