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
import { dayPrice } from '../../../core/money.js';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import FacilityAvailability from './FacilityAvailability.jsx';
import type { useCalendarData } from './useCalendarData.js';
import type { useReservationForm } from './useReservationForm.js';
import type { Facility } from '../types.js';
import ContactHint from '../../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

type Calendar = ReturnType<typeof useCalendarData>;
type Request = ReturnType<typeof useReservationForm>;

function WhenFields({ calendar, request, single }: { calendar: Calendar; request: Request; single: boolean }) {
  const { data, facId, setFacId, evDate, setEvDate } = calendar;
  const { selectedFac, hasHourly, effectiveMode, setRentalMode, startTime, setStartTime, endTime, setEndTime, dateBooked } = request;

  return (
    <fieldset className="form-section">
      <legend>What and when</legend>
      <Field label="Facility" required>
        <select name="facility_id" value={facId} onChange={(e) => setFacId(e.target.value)}>
          {data.facilities.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name} ({dayPrice(f.daily_fee, '/day')}{f.hourly_fee ? `, ${f.hourly_fee}` : ''})
            </option>
          ))}
        </select>
      </Field>
      <FacilityTerms facility={selectedFac} single={single} />
      {single && <FacilityAvailability calendar={calendar} facility={selectedFac} />}
      <div className="field-row">
        <Field label="Event Date" required>
          <input name="event_date" type="date" aria-invalid={dateBooked || undefined} aria-describedby={dateBooked ? 'res-date-booked-err' : undefined} value={evDate} onChange={(e) => setEvDate(e.target.value)} />
        </Field>
        {hasHourly && (
          <Field label="Rental Type">
            <select name="rental_mode" value={effectiveMode} onChange={(e) => setRentalMode(e.target.value)}>
              <option value="full_day">Full Day / 24hrs ({dayPrice(selectedFac!.daily_fee, '')})</option>
              <option value="hourly">Hourly ({selectedFac!.hourly_fee})</option>
            </select>
          </Field>
        )}
      </div>
      {effectiveMode === 'hourly' && (
        <div className="field-row">
          <Field label="Start Time" required>
            <input name="start_time" type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} />
          </Field>
          <Field label="End Time" required>
            <input name="end_time" type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} />
          </Field>
        </div>
      )}
      {dateBooked && (
        <div id="res-date-booked-err" className="error-msg" role="alert">
          {request.takenMessage}
        </div>
      )}
      <RentalTotal request={request} />
      <Field label="Event Type / Title (optional)" hint="For example: family reunion, birthday party.">
        <input name="event_title" maxLength={200} value={request.evTitle} onChange={(e) => request.setEvTitle(e.target.value)} />
      </Field>
      <Field label="Notes (optional)">
        <textarea name="notes" rows={3} maxLength={2000} value={request.reqNotes} onChange={(e) => request.setReqNotes(e.target.value)} />
      </Field>
    </fieldset>
  );
}

/** What this request would cost, before it is sent. */
function RentalTotal({ request }: { request: Request }) {
  const price = request.price;
  return (
    <p className="strong flush" role="status">
      {price && <>Total for this request: {price.total_text}{price.detail && <span className="muted"> ({price.detail})</span>}</>}
    </p>
  );
}

function FacilityTerms({ facility: selectedFac, single }: { facility: Facility | null; single: boolean }) {
  return (
    <>
      {selectedFac && (selectedFac.description || selectedFac.rules || selectedFac.capacity || selectedFac.hourly_fee || selectedFac.deposit_amount) && (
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

function ContactFields({ request }: { request: Request }) {
  const { reqName, setReqName, reqEmail, setReqEmail, reqPhone, setReqPhone } = request;

  return (
    <fieldset className="form-section">
      <legend>How to reach you</legend>
      <ContactHint />
      <Field label="Your Name" required>
        <input name="requester_name" autoComplete="name" maxLength={160} value={reqName} onChange={(e) => setReqName(e.target.value)} />
      </Field>
      <div className="field-row">
        <Field label="Email">
          <input name="requester_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={reqEmail} onChange={(e) => setReqEmail(e.target.value)} />
        </Field>
        <Field label="Phone">
          <input name="requester_phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} value={reqPhone} onChange={(e) => setReqPhone(e.target.value)} />
        </Field>
      </div>
    </fieldset>
  );
}

export default function ReservationForm({ calendar, request, single, busy }: {
  calendar: Calendar; request: Request; single: boolean; busy: boolean;
}) {
  const { dateBooked, msg, handleReserve } = request;

  return (
    <form className="form-stack" onSubmit={handleReserve}>
      <WhenFields calendar={calendar} request={request} single={single} />
      <ContactFields request={request} />
      <FormError error={msg.isError ? msg.error : null} />
      {msg.number && !msg.isError && (
        <SentConfirmation key={msg.number} heading={<>Your reservation number is <span className="reference">{msg.number}</span></>}>
          <p>{msg.text}</p>
        </SentConfirmation>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy} unavailable={dateBooked}>
          {busy ? 'Submitting…' : 'Submit Reservation Request'}
        </BusyButton>
      </div>
    </form>
  );
}
