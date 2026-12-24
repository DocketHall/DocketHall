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
import LiveStatus from '../../../core/LiveStatus.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';

function WhenFields({ calendar, request }) {
  const { data, facId, setFacId, evDate, setEvDate } = calendar;
  const { selectedFac, hasHourly, effectiveMode, setRentalMode, startTime, setStartTime, endTime, setEndTime, dateBooked } = request;

  return (
    <>
      <div className="row">
        <div className="field" style={{ flex: 2, minWidth: 'min(100%, 220px)' }}>
          <label htmlFor="res-facility">Facility *</label>
          <select aria-required="true" id="res-facility" value={facId} onChange={(e) => setFacId(e.target.value)}>
            {data.facilities.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name} ({f.daily_fee}/day{f.hourly_fee ? `, ${f.hourly_fee}/hr` : ''})
              </option>
            ))}
          </select>
        </div>
        <div className="field" style={{ flex: 1, minWidth: 'min(100%, 160px)' }}>
          <label htmlFor="res-date">Event Date *</label>
          <input id="res-date" type="date" required aria-invalid={dateBooked || undefined} aria-describedby={dateBooked ? 'res-date-booked-err' : undefined} value={evDate} onChange={(e) => setEvDate(e.target.value)} />
        </div>
        {hasHourly && (
          <div className="field" style={{ flex: 1, minWidth: 'min(100%, 220px)' }}>
            <label htmlFor="res-mode">Rental Type</label>
            <select id="res-mode" value={effectiveMode} onChange={(e) => setRentalMode(e.target.value)}>
              <option value="full_day">Full Day / 24hrs ({selectedFac.daily_fee})</option>
              <option value="hourly">Hourly ({selectedFac.hourly_fee}/hr)</option>
            </select>
          </div>
        )}
      </div>
      {effectiveMode === 'hourly' && (
        <div className="row">
          <div className="field" style={{ minWidth: 'min(100%, 150px)' }}>
            <label htmlFor="res-start">Start Time *</label>
            <input id="res-start" type="time" required value={startTime} onChange={(e) => setStartTime(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: 'min(100%, 150px)' }}>
            <label htmlFor="res-end">End Time *</label>
            <input id="res-end" type="time" required value={endTime} onChange={(e) => setEndTime(e.target.value)} />
          </div>
        </div>
      )}
    </>
  );
}

function FacilityTerms({ facility: selectedFac, single }) {
  return (
    <>
      {selectedFac && (selectedFac.description || selectedFac.rules || selectedFac.capacity || selectedFac.hourly_fee || selectedFac.deposit_amount) && (
        <div style={{ background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.6rem .75rem', fontSize: '.86rem' }}>
          <div>
            <strong>{selectedFac.name}</strong> — {selectedFac.daily_fee}/24hrs
            {selectedFac.hourly_fee ? ` or ${selectedFac.hourly_fee}/hr` : ''}
            {selectedFac.deposit_amount ? ` + ${selectedFac.deposit_amount} deposit` : ''}
            {selectedFac.capacity ? ` · Capacity: ${selectedFac.capacity}` : ''}
          </div>
          {!single && selectedFac.description && <div className="muted">{selectedFac.description}</div>}
          {selectedFac.rules && <div className="muted" style={{ marginTop: 2 }}>Rules: {selectedFac.rules}</div>}
        </div>
      )}
    </>
  );
}

function ContactFields({ request }) {
  const { reqName, setReqName, reqEmail, setReqEmail, reqPhone, setReqPhone, evTitle, setEvTitle, reqNotes, setReqNotes } = request;

  return (
    <>
      <div className="row">
        <div className="field" style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
          <label htmlFor="res-name">Your Name *</label>
          <input id="res-name" autoComplete="name" required value={reqName} onChange={(e) => setReqName(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
          <label htmlFor="res-email">Email</label>
          <input id="res-email" type="email" autoComplete="email" value={reqEmail} onChange={(e) => setReqEmail(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 'min(100%, 160px)' }}>
          <label htmlFor="res-phone">Phone</label>
          <input id="res-phone" type="tel" autoComplete="tel" value={reqPhone} onChange={(e) => setReqPhone(e.target.value)} />
        </div>
      </div>
      <div className="row">
        <div className="field" style={{ flex: 1, minWidth: 'min(100%, 200px)' }}>
          <label htmlFor="res-title">Event Type / Title (optional)</label>
          <input id="res-title" placeholder="e.g. Family Reunion, Birthday Party" value={evTitle} onChange={(e) => setEvTitle(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 'min(100%, 220px)' }}>
          <label htmlFor="res-notes">Notes (optional)</label>
          <input id="res-notes" value={reqNotes} onChange={(e) => setReqNotes(e.target.value)} />
        </div>
      </div>
    </>
  );
}

export default function ReservationForm({ calendar, request, single, busy }) {
  const { evDate } = calendar;
  const { selectedFac, dateBooked, msg, handleReserve } = request;

  return (
    <form onSubmit={handleReserve} style={{ display: 'grid', gap: '.75rem' }}>
      <WhenFields calendar={calendar} request={request} />
      <FacilityTerms facility={selectedFac} single={single} />
      {dateBooked && (
        <div id="res-date-booked-err" className="error-msg" role="alert">
          {selectedFac?.name || 'This facility'} is already reserved on {evDate}. Please choose another date.
        </div>
      )}
      <ContactFields request={request} />
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={busy} unavailable={dateBooked}>
          {busy ? 'Submitting…' : 'Submit Reservation Request'}
        </BusyButton>
      </div>
      <FormError
        error={msg.isError ? msg.error : null}
        fields={{
          requester_name: 'res-name',
          requester_email: 'res-email',
          requester_phone: 'res-phone',
          event_date: 'res-date',
          start_time: 'res-start',
          end_time: 'res-end',
          facility_id: 'res-facility',
          event_title: 'res-title',
          notes: 'res-notes',
        }}
      />
      <LiveStatus className="ok-msg">{msg.isError ? '' : msg.text}</LiveStatus>
    </form>
  );
}
