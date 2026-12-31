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
import FormError from '../../../core/FormError.jsx';
import FacilityFields from './FacilityFields.jsx';
import type { Dispatch, FormEvent, SetStateAction } from 'react';
import type { FacilityDraft } from './FacilityFields.jsx';

export default function FacilityAddForm({ form, setForm, adding, addErr, onSubmit }: {
  form: FacilityDraft;
  setForm: Dispatch<SetStateAction<FacilityDraft>>;
  adding: boolean;
  addErr: unknown;
  onSubmit: (e: FormEvent) => void;
}) {
  return (
    <form
      onSubmit={onSubmit}
      className="stack gap-below"
    >
      <FacilityFields form={form} setForm={setForm} />
      <FormError error={addErr} fields={{ name: 'calendarprefspage-facility-name', daily_fee: 'calendarprefspage-daily-fee', hourly_fee: 'calendarprefspage-hourly-fee-opt', hour_rounding: 'calendarprefspage-hour-rounding', deposit_amount: 'calendarprefspage-deposit-opt', capacity: 'calendarprefspage-capacity-optional', description: 'calendarprefspage-description', rules: 'calendarprefspage-rental-rules-notes' }} />
      <div>
        <BusyButton type="submit" className="btn sm primary" busy={adding}>Add Reservable Facility</BusyButton>
      </div>
    </form>
  );
}
