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
import type { ReactNode } from 'react';
import { useWatch } from 'react-hook-form';
import { dayPrice } from '../../../core/money.js';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import Form from '../../../core/Form.jsx';
import { useRentalPrice } from './useRentalPrice.js';
import type { RentalPriceOut } from '../../../core/apiTypes/index.js';
import { isTaken, takenText } from './takenTimes.js';
import { useReservationForm } from './useReservationForm.js';
import type { Me, ReservationAppForm, ReservationDraft } from './useReservationForm.js';
import type { BookedSlot, Facility } from '../types.js';
import ContactHint from '../../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

const rentsByTheHour = (facility: Facility) => Boolean((facility.hourly_fee || '').trim());

const hoursOf = (facility: Facility, values: Pick<ReservationDraft, 'rental_mode' | 'start_time' | 'end_time'>) => (
  { hourly: rentsByTheHour(facility) && values.rental_mode === 'hourly', start: values.start_time, end: values.end_time }
);

/** What this request would cost, before it is sent. */
function RentalTotal({ price }: { price: RentalPriceOut | null }) {
  return (
    <p className="strong flush" role="status">
      {price && <>Total for this request: {price.total_text}{price.detail && <span className="muted"> ({price.detail})</span>}</>}
    </p>
  );
}

function FacilityTerms({ facility: selectedFac, single }: { facility: Facility; single: boolean }) {
  return (
    <>
      {(selectedFac.description || selectedFac.rules || selectedFac.capacity || selectedFac.hourly_fee || selectedFac.deposit_amount) && (
        <div className="surface box-pad">
          <div>
            <strong>{selectedFac.name}</strong> — {dayPrice(selectedFac.daily_fee, '/24hrs')}
            {selectedFac.hourly_fee ? ` or ${selectedFac.hourly_fee}` : ''}
            {selectedFac.deposit_amount ? ` + ${selectedFac.deposit_amount} refundable deposit` : ''}
            {selectedFac.capacity ? ` · Capacity: ${selectedFac.capacity}` : ''}
          </div>
          {!single && selectedFac.description && <div className="muted">{selectedFac.description}</div>}
          {selectedFac.hourly_fee && selectedFac.hour_rounding === 'up' && <div className="muted">Part of an hour is charged as a whole hour.</div>}
          {selectedFac.rules && <div className="muted">Rules: {selectedFac.rules}</div>}
        </div>
      )}
    </>
  );
}

function ContactFields({ form }: { form: ReservationAppForm }) {
  return (
    <fieldset className="form-section">
      <legend>How to reach you</legend>
      <ContactHint />
      <Field label="Your Name" required>
        <input autoComplete="name" maxLength={160} {...form.register('requester_name')} />
      </Field>
      <div className="field-row">
        <Field label="Email">
          <input type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('requester_email')} />
        </Field>
        <Field label="Phone">
          <input type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('requester_phone')} />
        </Field>
      </div>
    </fieldset>
  );
}

/** The words that must be accepted, with the box to accept them. */
function RentalAgreement({ form, text }: { form: ReservationAppForm; text: string }) {
  const accepted = useWatch({ control: form.control, name: 'agreement' });
  return (
    <fieldset className="form-section">
      <legend>Rental agreement</legend>
      <div className="agreement-text" role="region" aria-label="Rental agreement" tabIndex={0}>{text}</div>
      <label className="check">
        <input type="checkbox" data-field="agreement" required checked={accepted === text} onChange={(e) => form.set('agreement', e.target.checked ? text : '')} />
        <span>I have read this agreement and accept it<RequiredMark /></span>
      </label>
    </fieldset>
  );
}

/** Asks for one facility on one day. `availability` is drawn above the date. */
export default function ReservationForm({
  me, facilities, facility, onFacility, date, onDate, slots, single, availability = null, paymentsEnabled, onSent,
}: {
  me?: Me;
  facilities: Facility[];
  facility: Facility;
  onFacility: (id: string) => void;
  date: string;
  onDate: (iso: string) => void;
  slots: BookedSlot[];
  single: boolean;
  availability?: ReactNode;
  paymentsEnabled: boolean;
  /** Is given the number of the new reservation. */
  onSent: (number: string) => void;
}) {
  const daySlots = slots.filter((b) => date && b.facility_id === facility.id && b.event_date === date);
  const { form, sent } = useReservationForm({
    me,
    paymentsEnabled,
    onSent,
    placeOf: (values) => {
      const hours = hoursOf(facility, values);
      return isTaken(daySlots, hours) ? null : { facility_id: facility.id, event_date: date, hourly: hours.hourly };
    },
  });
  const [rental_mode, start_time, end_time] = useWatch({ control: form.control, name: ['rental_mode', 'start_time', 'end_time'] });
  const hours = hoursOf(facility, { rental_mode, start_time, end_time });
  const hasHourly = rentsByTheHour(facility);
  const taken = isTaken(daySlots, hours);
  const price = useRentalPrice(facility.id, hours);

  return (
    <Form of={form} className="form-stack">
      <fieldset className="form-section">
        <legend>What and when</legend>
        <Field label="Facility" required>
          <select name="facility_id" value={String(facility.id)} onChange={(e) => onFacility(e.target.value)}>
            {facilities.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name} ({dayPrice(f.daily_fee, '/day')}{f.hourly_fee ? `, ${f.hourly_fee}` : ''})
              </option>
            ))}
          </select>
        </Field>
        <FacilityTerms facility={facility} single={single} />
        {availability}
        <div className="field-row">
          <Field label="Event Date" required>
            <input name="event_date" type="date" aria-invalid={taken || undefined} aria-describedby={taken ? 'res-date-booked-err' : undefined} value={date} onChange={(e) => onDate(e.target.value)} />
          </Field>
          {hasHourly && (
            <Field label="Rental Type">
              <select {...form.register('rental_mode')}>
                <option value="full_day">Full Day / 24hrs ({dayPrice(facility.daily_fee, '')})</option>
                <option value="hourly">Hourly ({facility.hourly_fee})</option>
              </select>
            </Field>
          )}
        </div>
        {hours.hourly && (
          <div className="field-row">
            <Field label="Start Time" required>
              <input type="time" {...form.register('start_time')} />
            </Field>
            <Field label="End Time" required>
              <input type="time" {...form.register('end_time')} />
            </Field>
          </div>
        )}
        {taken && (
          <div id="res-date-booked-err" className="error-msg" role="alert">
            {takenText(facility.name, date, daySlots, { hourly: hours.hourly, hasHourly })}
          </div>
        )}
        <RentalTotal price={price} />
        <Field label="Event Type / Title (optional)" hint="For example: family reunion, birthday party.">
          <input maxLength={200} {...form.register('event_title')} />
        </Field>
        <Field label="Notes (optional)">
          <textarea rows={3} maxLength={2000} {...form.register('notes')} />
        </Field>
      </fieldset>
      <ContactFields form={form} />
      {(facility.agreement || '').trim() && <RentalAgreement form={form} text={facility.agreement} />}
      {sent && (
        <SentConfirmation key={sent.number} heading={<>Your reservation number is <span className="reference">{sent.number}</span></>}>
          <p>{sent.text}</p>
        </SentConfirmation>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy} unavailable={taken}>
          {form.busy ? 'Submitting…' : 'Submit Reservation Request'}
        </BusyButton>
      </div>
    </Form>
  );
}
