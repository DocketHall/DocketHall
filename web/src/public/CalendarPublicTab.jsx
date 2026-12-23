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


import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import { useResultAnnouncement } from './useResultAnnouncement.js';
import { formatDateOnly, formatTime12h } from '../core/api.js';
import LoadingSkeleton from '../core/LoadingSkeleton.jsx';
import StatusBadge from '../core/StatusBadge.jsx';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import ProgramsPublicSection from './ProgramsPublicSection.jsx';
import SpotsPublicSection from './SpotsPublicSection.jsx';
import { hasPayableFee } from '../core/money.js';
import { publicJson, startCheckout } from './publicJson.js';
import { useCheckoutReturn } from './useCheckoutReturn.js';
import DataTable from '../core/DataTable.jsx';

const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const kindLabel = (it) => (it.kind === 'meeting' ? 'Mtg' : it.kind === 'reservation' ? 'Booked' : 'Event');

/**
 * mode "all" is the calendar with everything that can be reserved; "calendar" is the calendar alone,
 * with a link to the reservation pages; "facility" is the request form for one facility (none when
 * facilityId is null, which leaves only the status lookup).
 */
export default function CalendarPublicTab({ me = null, features = {}, mode = 'all', facilityId = null, onBrowseRentals = null }) {
  const single = mode === 'facility';
  const initialContact = loadKnownContact(me);
  const [month, setMonth] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
  });
  const [data, setData] = useState({ facilities: [], items: [], booked_slots: [] });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [facId, setFacId] = useState(facilityId ? String(facilityId) : '');
  const [evDate, setEvDate] = useState('');
  const [rentalMode, setRentalMode] = useState('full_day');
  const [startTime, setStartTime] = useState('09:00');
  const [endTime, setEndTime] = useState('11:00');
  const [evTitle, setEvTitle] = useState('');
  const [reqName, setReqName] = useState(initialContact.name);
  const [reqEmail, setReqEmail] = useState(initialContact.email);
  const [reqPhone, setReqPhone] = useState(initialContact.phone);

  useEffect(() => {
    if (me?.email) setReqEmail((prev) => prev || me.email.trim());
  }, [me?.email]);
  const [reqNotes, setReqNotes] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const { paymentsEnabled, paymentChecks, payMsg } = useCheckoutReturn(!single);
  const [resLookupNum, setResLookupNum] = useState('');
  const [resLookupRes, setResLookupRes] = useState(null);
  const [resLookupErr, setResLookupErr] = useState('');
  const [resLookupBusy, setResLookupBusy] = useState(false);

  const loadSeqRef = useRef(0);
  const loadMonth = useCallback(() => {
    const seq = ++loadSeqRef.current;
    setLoading(true);
    setLoadError('');
    publicJson(single ? '/api/calendar/facilities/public' : `/api/calendar/public?month=${encodeURIComponent(month)}`)
      .then((d) => {
        if (seq !== loadSeqRef.current) return;
        const facs = (d.facilities || []).filter((f) => !single || f.id === facilityId);
        setData(single ? { items: [], booked_slots: d.booked_slots || [], facilities: facs } : d);
        if (facs.length) {
          setFacId((prev) => (prev && facs.some((f) => String(f.id) === String(prev)) ? prev : String(facs[0].id)));
        }
      })
      .catch((err) => {
        if (seq !== loadSeqRef.current) return;
        // Keep the facilities so a request in progress is not lost, but never show another month's events.
        setData((prev) => ({ ...prev, items: [] }));
        setLoadError(err.message);
      })
      .finally(() => { if (seq === loadSeqRef.current) setLoading(false); });
  }, [month, single, facilityId]);

  useEffect(() => { loadMonth(); }, [loadMonth]);

  function shiftMonth(delta) {
    const [y, m] = month.split('-').map(Number);
    const dt = new Date(y, m - 1 + delta, 1);
    setMonth(`${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`);
  }

  const [yr, mo] = month.split('-').map(Number);
  const firstDow = new Date(yr, mo - 1, 1).getDay();
  const daysInMonth = new Date(yr, mo, 0).getDate();
  const monthLabel = new Date(yr, mo - 1, 1).toLocaleString(undefined, { month: 'long', year: 'numeric' });
  const cells = [...Array(firstDow).fill(null), ...Array.from({ length: daysInMonth }, (_, i) => i + 1)];
  while (cells.length % 7) cells.push(null);
  const weeks = Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
  useResultAnnouncement(month, single || loading || loadError ? null : `Showing ${monthLabel}`);
  const itemsByDay = useMemo(() => {
    const m = {};
    for (const it of data.items || []) {
      if (!m[it.event_date]) m[it.event_date] = [];
      m[it.event_date].push(it);
    }
    return m;
  }, [data.items]);

  const selectedFac = (data.facilities || []).find((f) => String(f.id) === String(facId)) || null;
  const hasHourly = Boolean((selectedFac?.hourly_fee || '').trim());
  const effectiveMode = hasHourly ? rentalMode : 'full_day';

  const daySlots = (data.booked_slots || []).filter(
    (b) => evDate && facId && String(b.facility_id) === String(facId) && b.event_date === evDate,
  );
  const dateBooked = Boolean(
    daySlots.some((b) => {
      if ((b.rental_mode || 'full_day') === 'full_day' || effectiveMode === 'full_day') return true;
      if (!startTime || !endTime || !b.start_time || !b.end_time) return false;
      return startTime < b.end_time && endTime > b.start_time;
    }),
  );

  async function handleReserve(e) {
    e.preventDefault();
    if (busy || dateBooked) return;
    setMsg({ text: '', isError: false });
    setBusy(true);
    try {
      const res = await publicJson('/api/calendar/reservations/public', {
        method: 'POST',
        body: JSON.stringify({
          facility_id: Number(facId),
          event_date: evDate,
          rental_mode: effectiveMode,
          start_time: effectiveMode === 'hourly' ? startTime : '',
          end_time: effectiveMode === 'hourly' ? endTime : '',
          event_title: evTitle.trim(),
          requester_name: reqName.trim(),
          requester_email: reqEmail.trim(),
          requester_phone: reqPhone.trim(),
          notes: reqNotes.trim(),
        }),
      }, 'Reservation request failed');
      saveKnownContact({ name: reqName, email: reqEmail, phone: reqPhone });
      setMsg({
        text: res.needs_email_confirmation
          ? `Request ${res.reservation_number} is not finished yet. We sent an email to ${reqEmail.trim()}. Open the link in it within 24 hours to send your request to staff. The date is not held for you until then.`
          : `Request ${res.reservation_number} submitted for ${res.facility_name} on ${formatDateOnly(res.event_date)}. Staff will confirm shortly.${
          paymentsEnabled && hasPayableFee(res.fee_amount) ? ' Once it is approved, look it up below by its number to pay online.' : ''
        }`,
        isError: false,
      });
      setResLookupNum(res.reservation_number || '');
      setEvTitle('');
      setReqNotes('');
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {payMsg.text && (
        <div className={payMsg.isError ? 'error-msg' : 'ok-msg'} role={payMsg.isError ? 'alert' : 'status'} style={{ margin: 0 }}>
          {payMsg.text}
        </div>
      )}
      {!single && (
      <div className="card">
        <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.75rem' }}>
          <p className="muted" style={{ margin: 0 }}>
            Public meetings, community events, and facility availability.
          </p>
          <div className="actions">
            <button type="button" className="btn sm" aria-label="Previous month" onClick={() => shiftMonth(-1)}>&larr; Previous</button>
            <strong style={{ minWidth: 140, textAlign: 'center' }}>{monthLabel}</strong>
            <button type="button" className="btn sm" aria-label="Next month" onClick={() => shiftMonth(1)}>Next &rarr;</button>
          </div>
        </div>

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading calendar…" />
        ) : loadError ? (
          <div role="alert" className="error-msg" style={{ margin: 0 }}>
            The calendar could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={loadMonth}>Try Again</button>
          </div>
        ) : (
          <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.65rem', marginBottom: '.65rem', fontSize: '.78rem', color: 'var(--cd-slate-700)' }} aria-label="Calendar legend">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', padding: '2px 7px', borderRadius: 4, background: 'var(--cd-blue-50)', color: 'var(--cd-blue-700)', border: '1px solid var(--cd-blue-200)', fontWeight: 600 }}>Mtg: Meeting</span>
            {features.reservations !== false && (
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', padding: '2px 7px', borderRadius: 4, background: 'var(--cd-red-50)', color: 'var(--cd-red-800)', border: '1px solid var(--cd-red-200)', fontWeight: 600 }}>Booked: Reservation</span>
            )}
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', padding: '2px 7px', borderRadius: 4, background: 'var(--cd-emerald-50)', color: 'var(--cd-emerald-800)', border: '1px solid var(--cd-emerald-200)', fontWeight: 600 }}>Event: City Event</span>
          </div>
          <div role="region" aria-label="Calendar month" tabIndex={0}>
          <table className="cal-grid">
            <caption className="sr-only">{`Events in ${monthLabel}`}</caption>
            <thead>
              <tr>
                {WEEKDAYS.map((d) => (
                  <th key={d} scope="col"><span aria-hidden="true">{d.slice(0, 3)}</span><span className="sr-only">{d}</span></th>
                ))}
              </tr>
            </thead>
            <tbody>
              {weeks.map((week, w) => (
                <tr key={`${month}-w${w}`}>
                  {week.map((dayNum, i) => {
                    if (!dayNum) return <td key={`pad-${w}-${i}`} className="cal-pad" />;
                    const iso = `${month}-${String(dayNum).padStart(2, '0')}`;
                    const dayItems = itemsByDay[iso] || [];
                    return (
                      <td key={iso} className={evDate === iso ? 'cal-selected' : undefined} onClick={() => setEvDate(iso)}>
                        <button
                          type="button"
                          className="cal-day"
                          aria-pressed={evDate === iso}
                          aria-label={`${dayNum} ${WEEKDAYS[i]} — ${iso}${dayItems.length ? `, ${dayItems.length} event(s)` : ''}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            setEvDate(iso);
                          }}
                        >
                          {dayNum}
                          <span className="cal-weekday" aria-hidden="true"> {WEEKDAYS[i]}</span>
                        </button>
                        {dayItems.length > 0 && (
                          <ul>
                            {dayItems.map((it) => (
                              <li key={it.uid} className={`cal-event cal-${it.kind === 'meeting' || it.kind === 'reservation' ? it.kind : 'event'}`}>
                                <strong>{kindLabel(it)}:</strong> <span>{it.title}</span>
                                {it.start_time ? ` (${formatTime12h(it.start_time)})` : ''}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          {evDate && evDate.startsWith(month) && (
            <section aria-labelledby="cal-day-heading" style={{ marginTop: '.85rem' }}>
              <h2 id="cal-day-heading" style={{ margin: '0 0 .35rem', fontSize: '1rem' }}>
                {new Date(`${evDate}T00:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}
              </h2>
              {(itemsByDay[evDate] || []).length === 0 ? (
                <p className="muted" style={{ margin: 0 }}>Nothing is scheduled on this day.</p>
              ) : (
                <ul style={{ margin: 0, paddingLeft: '1.2rem' }}>
                  {itemsByDay[evDate].map((it) => (
                    <li key={it.uid}>
                      <strong>{kindLabel(it)}:</strong> {it.title}
                      {it.category ? ` — ${it.category}` : ''}
                      {it.start_time ? `, ${formatTime12h(it.start_time)}` : ''}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
          </>
        )}

        {(data.items || []).filter((it) => it.kind === 'meeting' || it.kind === 'event').length > 0 && (
          <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid var(--cd-slate-200)' }}>
            <h2 style={{ fontSize: '1rem', margin: '0 0 .45rem' }}>
              Meetings &amp; City Events This Month
            </h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
              {(data.items || [])
                .filter((it) => it.kind === 'meeting' || it.kind === 'event')
                .map((it) => {
                  const rawId = String(it.uid || '').split('-')[1];
                  return (
                    <div key={it.uid} className="between" style={{ fontSize: '.86rem', padding: '.3rem .5rem', background: 'var(--cd-slate-50)', borderRadius: 6, gap: '.5rem' }}>
                      <div>
                        <strong>{formatDateOnly(it.event_date)}</strong>
                        {it.start_time ? ` · ${formatTime12h(it.start_time)}` : ''} — {it.title}
                      </div>
                      {rawId && (
                        <a
                          className="btn sm"
                          aria-label={`Add to Calendar (.ics): ${it.title} (${formatDateOnly(it.event_date)})`}
                          href={`/api/calendar/public/ics?kind=${encodeURIComponent(it.kind)}&item_id=${encodeURIComponent(rawId)}`}
                        >
                          <span aria-hidden="true">+ </span>Add to Calendar (.ics)
                        </a>
                      )}
                    </div>
                  );
                })}
            </div>
          </div>
        )}
      </div>
      )}

      {mode === 'calendar' && onBrowseRentals && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Reservations &amp; Rentals</h2>
          <p className="muted">See what the city rents and book it online.</p>
          <a className="btn primary" href="/reserve" onClick={(e) => { e.preventDefault(); onBrowseRentals(); }}>
            Browse reservations &amp; rentals
          </a>
        </div>
      )}

      {single && loadError && (
        <div role="alert" className="error-msg">
          The request form could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadMonth}>Try Again</button>
        </div>
      )}

      {features.reservations !== false && (single || (mode === 'all' && (data.facilities || []).length > 0)) && (
        <div className="card">
          {single && !selectedFac ? null : (
          <>
          <h2 style={{ marginTop: 0 }}>{single ? 'Request this facility' : 'Reserve a City Facility'}</h2>
          {!single && (
          <>
          <div className="table-scroll" role="region" tabIndex={0} aria-label="Facility rental comparison" style={{ marginBottom: '1rem' }}>
            <DataTable aria-label="Facility rental comparison">
              <thead>
                <tr>
                  <th scope="col">Facility</th>
                  <th scope="col">Daily Rate</th>
                  <th scope="col">Hourly Rate</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {data.facilities.map((f) => (
                  <tr key={`cmp-${f.id}`}>
                    <td><strong>{f.name}</strong>{f.capacity ? <div className="muted" style={{ fontSize: '.78rem' }}>Capacity: {f.capacity}</div> : null}</td>
                    <td>{f.daily_fee || 'Free'}</td>
                    <td>{f.hourly_fee ? `${f.hourly_fee}/hr` : 'Full day only'}</td>
                    <td>
                      <button
                        type="button"
                        className={`btn sm${String(facId) === String(f.id) ? ' primary' : ''}`}
                        aria-pressed={String(facId) === String(f.id)}
                        onClick={() => setFacId(String(f.id))}
                      >
                        {String(facId) === String(f.id) ? 'Selected' : 'Select'}
                        {' '}<span className="sr-only">{f.name}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
          <p className="muted" style={{ marginTop: 0 }}>
            Click a date on the calendar above or choose a date below to request a reservation.
          </p>
          </>
          )}
          <form onSubmit={handleReserve} style={{ display: 'grid', gap: '.75rem' }}>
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
            {dateBooked && (
              <div id="res-date-booked-err" className="error-msg" role="alert">
                {selectedFac?.name || 'This facility'} is already reserved on {evDate}. Please choose another date.
              </div>
            )}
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
            {msg.text && !msg.isError && <div className="ok-msg" role="status">{msg.text}</div>}
          </form>
          </>
          )}

          <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid var(--cd-slate-200)', maxWidth: 680 }}>
            <h3 style={{ fontSize: '.92rem', margin: '0 0 .4rem' }}>Check Existing Reservation Status</h3>
            <form
              className="row"
              style={{ gap: '.5rem' }}
              onSubmit={async (e) => {
                e.preventDefault();
                setResLookupErr('');
                setResLookupRes(null);
                setResLookupBusy(true);
                try {
                  setResLookupRes(await publicJson(
                    `/api/calendar/reservations/public-lookup?reservation_number=${encodeURIComponent(resLookupNum.trim())}`,
                    {},
                    'Reservation not found',
                  ));
                } catch (ex) {
                  setResLookupErr(ex.message);
                } finally {
                  setResLookupBusy(false);
                }
              }}
            >
              <label className="labelled-field">
                <span>Reservation number (required)</span>
                <input
                  aria-label="Reservation number (required)"
                  required
                  aria-invalid={Boolean(resLookupErr) || undefined}
                  aria-describedby={resLookupErr ? 'res-lookup-err' : undefined}
                  placeholder="Enter Reservation # (e.g. RES-2026-0001)"
                  value={resLookupNum}
                  onChange={(e) => setResLookupNum(e.target.value)}
                />
              </label>
              <BusyButton type="submit" className="btn sm" busy={resLookupBusy}>{resLookupBusy ? 'Checking…' : 'Check Status'}</BusyButton>
            </form>
            {resLookupErr && <div id="res-lookup-err" className="error-msg" role="alert" style={{ marginTop: '.4rem' }}>{resLookupErr}</div>}
            {resLookupRes && (
              <div role="status" aria-live="polite" style={{ marginTop: '.5rem', padding: '.6rem', border: '1px solid var(--cd-slate-300)', borderRadius: 6, background: 'var(--cd-slate-50)', fontSize: '.88rem' }}>
                <strong>{resLookupRes.reservation_number}</strong> — {resLookupRes.facility_name} on {formatDateOnly(resLookupRes.event_date)}{' '}
                <StatusBadge status={resLookupRes.status} />{' '}
                <span className="badge">{resLookupRes.payment_status} ({resLookupRes.fee_amount || '$0'})</span>
                {resLookupRes.staff_notes && <div className="muted" style={{ marginTop: '.25rem' }}>Staff note: {resLookupRes.staff_notes}</div>}
                {paymentsEnabled && resLookupRes.id && resLookupRes.status === 'approved'
                  && resLookupRes.payment_status === 'unpaid' && hasPayableFee(resLookupRes.fee_amount) && (
                  <div style={{ marginTop: '.5rem' }}>
                    <BusyButton
                      className="btn sm primary"
                      busy={busy}
                      onClick={async () => {
                        setBusy(true);
                        setResLookupErr('');
                        try {
                          await startCheckout('reservation', resLookupRes.id, resLookupRes.reservation_number);
                        } catch (err) {
                          setResLookupErr(err.message);
                          setBusy(false);
                        }
                      }}
                    >
                      {busy ? 'Please wait…' : `Pay Rental Fee Online (${resLookupRes.fee_amount})`}
                    </BusyButton>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {mode === 'all' && features.spot_reservations !== false && <SpotsPublicSection me={me} stripeEnabled={paymentsEnabled} paymentChecks={paymentChecks} />}
      {mode === 'all' && features.programs !== false && <ProgramsPublicSection me={me} stripeEnabled={paymentsEnabled} />}
    </div>
  );
}


