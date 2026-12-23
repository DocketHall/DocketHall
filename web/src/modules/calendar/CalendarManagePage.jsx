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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { api, formatTime12h, toTimeInputValue, todayIso, formatDateOnly } from '../../core/api.js';
import ActionMenu from '../../core/ActionMenu.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { changedFields, formPayload } from '../../core/formFields.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import ProgramsManageTab from './ProgramsManageTab.jsx';
import SpotsManageTab from './SpotsManageTab.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { useFeature } from '../../core/features.js';
import RowActions from '../../core/RowActions.jsx';

const EMPTY_EVENT = {
  title: '',
  event_date: '',
  start_time: '',
  end_time: '',
  location: '',
  category: 'Community Event',
  description: '',
  is_public: true,
};

/** Today and later first (soonest at the top), then past dates with the latest first. */
function upcomingFirst(rows) {
  const today = todayIso();
  const upcoming = rows.filter((r) => r.event_date >= today);
  const past = rows.filter((r) => !(r.event_date >= today));
  return [...upcoming, ...past.reverse()];
}

/** Time picker that keeps older free-text times (for example "Noon") until staff replace them. */
function EventTimeField({ id, label, value, onChange }) {
  const pickerValue = toTimeInputValue(value);
  const legacy = value && !pickerValue;
  return (
    <div className="field" style={{ minWidth: 130 }}>
      <label htmlFor={id}>{label}</label>
      <input id={id} type="time" aria-describedby={legacy ? `${id}-saved` : undefined} value={pickerValue} onChange={(e) => onChange(e.target.value)} />
      {legacy && (
        <div id={`${id}-saved`} className="muted" style={{ fontSize: '.78rem' }}>
          Saved as “{value}”.{' '}
          <button type="button" className="btn sm" aria-label={`Clear ${label.toLowerCase()}`} onClick={() => { document.getElementById(id)?.focus(); onChange(''); }}>Clear</button>
        </div>
      )}
    </div>
  );
}

export default function CalendarManagePage({ initialTab = '' }) {
  const showToast = useToast();
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const spotsOn = useFeature('reservations', 'spot_reservations');
  const eventsOn = useFeature('calendar', 'events');
  const tabs = useMemo(
    () => [rentalsOn && 'reservations', eventsOn && 'events', programsOn && 'programs', spotsOn && 'spots'].filter(Boolean),
    [rentalsOn, eventsOn, programsOn, spotsOn],
  );
  const [tab, setTab] = useUrlTab('calendar-manage', tabs, tabs[0], initialTab);
  const [reservations, setReservations] = useState([]);
  const [events, setEvents] = useState([]);
  const [programCount, setProgramCount] = useState(0);
  const [statusFilter, setStatusFilter] = useState('all');
  const [editingEvId, setEditingEvId] = useState(null);
  const [editingRes, setEditingRes] = useState(null);
  const [savingRes, setSavingRes] = useState(false);
  const [savingEv, setSavingEv] = useState(false);
  const [busyResId, setBusyResId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  // The event as it was opened, so that saving sends only what was changed.
  const openedEventRef = useRef(null);
  const loadSeqRef = useRef(0);

  const [evForm, setEvForm] = useState(EMPTY_EVENT);
  const [evErr, setEvErr] = useState(null);
  const [resErr, setResErr] = useState(null);
  const eventsHeadingRef = useViewFocus(editingEvId);
  usePageTitle({ reservations: 'Facility Reservations', events: 'City Events and Closures', programs: 'Programs and Activities' }[tab]);

  const loadAll = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    try {
      const [resList, evList] = await Promise.all([
        rentalsOn ? fetchAllPages(`/api/calendar/reservations?status=${encodeURIComponent(statusFilter)}`) : Promise.resolve([]),
        eventsOn ? fetchAllPages('/api/calendar/events') : Promise.resolve([]),
      ]);
      if (seq !== loadSeqRef.current) return;
      setReservations(resList);
      setEvents(evList);
      setLoadError('');
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      setLoadError(err.message || 'The calendar could not be loaded');
    } finally {
      if (seq === loadSeqRef.current) setLoading(false);
    }
  }, [statusFilter, rentalsOn, eventsOn]);

  useEffect(() => {
    // Rows of the previous status filter must not stay under the new one.
    setReservations([]);
    setLoading(true);
    loadAll();
  }, [loadAll]);

  const reservationsPg = usePagination(useMemo(() => upcomingFirst(reservations), [reservations]), 25);
  const eventsPg = usePagination(useMemo(() => upcomingFirst(events), [events]), 25);

  async function patchReservation(r, patch, message) {
    if (busyResId) return;
    const restore = holdFocus();
    setBusyResId(r.id);
    try {
      await api(`/api/calendar/reservations/${r.id}`, { method: 'PATCH', body: JSON.stringify(patch) });
      showToast(message, 'ok');
      await loadAll();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusyResId(null);
      restore();
    }
  }

  function closeEvent() {
    openedEventRef.current = null;
    setEditingEvId(null);
    setEvForm(EMPTY_EVENT);
    setEvErr(null);
  }

  function openEvent(ev) {
    openedEventRef.current = ev;
    setEditingEvId(ev.id);
    setEvForm({ ...EMPTY_EVENT, ...formPayload(EMPTY_EVENT, ev) });
  }
  useEditAddress('event', { rows: events, editingId: editingEvId, open: openEvent, close: closeEvent });

  function changeStatusFilter(next) {
    setStatusFilter(next);
    reservationsPg.setPage(1);
  }

  useEffect(() => {
    const onAiAction = () => loadAll();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return (
    <section id="section-calendar-manage">
      <h1>{rentalsOn ? 'Reservations & Events' : 'Calendar & Events'}</h1>

      <div className="tabs" role="tablist" aria-label="Calendar management sections" onKeyDown={handleTabListKeyDown}>
        {rentalsOn && (
          <button role="tab" aria-selected={tab === 'reservations'} tabIndex={tab === 'reservations' ? 0 : -1} type="button" className={`btn sm${tab === 'reservations' ? ' active' : ''}`} onClick={() => setTab('reservations')}>
            Facility Reservations ({reservations.length})
          </button>
        )}
        {eventsOn && (
          <button role="tab" aria-selected={tab === 'events'} tabIndex={tab === 'events' ? 0 : -1} type="button" className={`btn sm${tab === 'events' ? ' active' : ''}`} onClick={() => setTab('events')}>
            City Events &amp; Closures ({events.length})
          </button>
        )}
        {programsOn && (
          <button role="tab" aria-selected={tab === 'programs'} tabIndex={tab === 'programs' ? 0 : -1} type="button" className={`btn sm${tab === 'programs' ? ' active' : ''}`} onClick={() => setTab('programs')}>
            Programs &amp; Activities ({programCount})
          </button>
        )}
        {spotsOn && (
          <button role="tab" aria-selected={tab === 'spots'} tabIndex={tab === 'spots' ? 0 : -1} type="button" className={`btn sm${tab === 'spots' ? ' active' : ''}`} onClick={() => setTab('spots')}>
            Pick-a-Spot
          </button>
        )}
      </div>

      {loadError && tab !== 'programs' && tab !== 'spots' && (
        <div role="alert" className="error-msg">
          {rentalsOn ? 'Reservations and events' : 'Events'} could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadAll}>Try Again</button>
        </div>
      )}

      {tab === 'spots' ? (
        <SpotsManageTab />
      ) : tab === 'programs' ? (
        <ProgramsManageTab onCountChange={setProgramCount} />
      ) : tab === 'reservations' ? (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem' }}>
            <h2 style={{ margin: 0 }}>Reservation Requests</h2>
            <select aria-label="Status Filter" value={statusFilter} onChange={(e) => changeStatusFilter(e.target.value)} style={{ width: 'auto' }}>
              <option value="all">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="declined">Declined</option>
              <option value="cancelled">Cancelled</option>
              <option value="unconfirmed">Waiting for Email Confirmation</option>
            </select>
          </div>
          <p className="muted" style={{ marginTop: 0, fontSize: '.84rem' }}>Changing a payment status saves at once.</p>
          {!reservations.length && (loading || loadError) ? (
            loading && <LoadingSkeleton variant="table" label="Loading reservations…" />
          ) : !reservations.length ? (
            <EmptyState>No facility reservations found.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="Reservation Requests" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Reservation Requests">
              <thead>
                <tr>
                  <th scope="col">Reservation #</th>
                  <th scope="col">Facility</th>
                  <th scope="col">Event Date</th>
                  <th scope="col">Requester</th>
                  <th scope="col">Fee / Payment</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {reservationsPg.pageItems.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.reservation_number}</strong></td>
                    <td>
                      <div><strong>{r.facility_name}</strong></div>
                      {r.event_title && <div className="muted" style={{ fontSize: '.82rem' }}>{r.event_title}</div>}
                      {r.notes && <div className="muted" style={{ fontSize: '.78rem' }}>Note: {r.notes}</div>}
                      {r.staff_notes && <div style={{ fontSize: '.78rem', color: 'var(--cd-sky-700)' }}>Staff: {r.staff_notes}</div>}
                    </td>
                    <td>
                      <div>{formatDateOnly(r.event_date)}</div>
                      <div className="muted" style={{ fontSize: '.8rem' }}>
                        {r.rental_mode === 'hourly' && r.start_time && r.end_time
                          ? `${formatTime12h(r.start_time)}–${formatTime12h(r.end_time)} (Hourly)`
                          : 'Full Day (24hrs)'}
                      </div>
                    </td>
                    <td>
                      <div>{r.requester_name}</div>
                      <div className="muted" style={{ fontSize: '.82rem' }}>
                        {[r.requester_email, r.requester_phone].filter(Boolean).join(' · ') || '—'}
                      </div>
                      {r.contact_verified === false && (
                        <div style={{ fontSize: '.78rem', fontWeight: 600 }}>
                          Contact not verified. {r.status === 'pending' ? 'This request does not hold the date.' : ''}
                        </div>
                      )}
                    </td>
                    <td>
                      <div>{r.fee_amount}</div>
                      <select
                        aria-label={`Payment status for ${r.reservation_number}`}
                        title="Saves when changed"
                        data-focus-key={`res-pay-${r.id}`}
                        value={r.payment_status}
                        style={{ width: 'auto', fontSize: '.78rem', padding: '2px 5px', marginTop: 2 }}
                        aria-disabled={busyResId === r.id || undefined}
                        onChange={(e) => patchReservation(r, { payment_status: e.target.value }, 'Payment status updated')}
                      >
                        <option value="unpaid">Unpaid</option>
                        <option value="paid">Paid</option>
                        <option value="waived">Waived</option>
                      </select>
                    </td>
                    <td>
                      <StatusBadge status={r.status} label={r.status === 'unconfirmed' ? 'Waiting for email confirmation' : undefined} />
                    </td>
                    <td>
                      <div className="actions">
                        {r.status !== 'approved' && (
                          <BusyButton
                            type="button"
                            className="btn sm primary"
                            aria-label={`Approve reservation ${r.reservation_number}`}
                            data-focus-key={`res-approve-${r.id}`}
                            data-focus-group="res-approve"
                            busy={busyResId === r.id}
                            onClick={() => patchReservation(r, { status: 'approved' }, `${r.reservation_number} approved`)}
                          >
                            Approve
                          </BusyButton>
                        )}
                        <ActionMenu
                          label={`More actions for reservation ${r.reservation_number}`}
                          items={[
                            {
                              label: 'Decline',
                              ariaLabel: `Decline reservation ${r.reservation_number}`,
                              hidden: r.status !== 'pending',
                              disabled: busyResId === r.id,
                              onClick: () => patchReservation(r, { status: 'declined' }, `${r.reservation_number} declined`),
                            },
                            {
                              label: 'Edit Notes & Fee',
                              onClick: () => setEditingRes({
                                original: r,
                                id: r.id,
                                reservation_number: r.reservation_number,
                                fee_amount: r.fee_amount || '',
                                staff_notes: r.staff_notes || '',
                              }),
                            },
                            {
                              label: 'Cancel Reservation',
                              hidden: r.status === 'cancelled',
                              disabled: busyResId === r.id,
                              onClick: () => patchReservation(r, { status: 'cancelled' }, `${r.reservation_number} cancelled`),
                            },
                            {
                              label: 'Delete',
                              danger: true,
                              onClick: async () => {
                                const restore = holdFocus();
                                if (!(await confirmAction(`Delete reservation ${r.reservation_number}?`))) return;
                                await api(`/api/calendar/reservations/${r.id}`, { method: 'DELETE' });
                                await loadAll();
                                announce(`Deleted reservation ${r.reservation_number}`);
                                restore();
                              },
                            },
                          ]}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={reservationsPg.page}
              totalPages={reservationsPg.totalPages}
              totalItems={reservationsPg.totalItems}
              pageSize={reservationsPg.pageSize}
              onPageChange={reservationsPg.setPage}
              onPageSizeChange={reservationsPg.setPageSize}
            />
            </>
          )}
        </div>
      ) : (
        <div className="card">
          <h2 ref={eventsHeadingRef} tabIndex={-1} style={{ marginTop: 0 }}>City Events, Holidays &amp; Closures</h2>
          <p className="muted" style={{ marginTop: 0 }}>
            Finalized council/board meetings appear on the Public Calendar automatically. Add community events, holidays, or public works notices below.
          </p>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (savingEv) return;
              setSavingEv(true);
              setEvErr(null);
              try {
                const payload = formPayload(EMPTY_EVENT, evForm);
                if (editingEvId) {
                  const changes = changedFields(payload, formPayload(EMPTY_EVENT, openedEventRef.current));
                  if (Object.keys(changes).length) {
                    await api(`/api/calendar/events/${editingEvId}`, { method: 'PATCH', body: JSON.stringify(changes) });
                  }
                  showToast('Calendar event updated', 'ok');
                } else {
                  await api('/api/calendar/events', { method: 'POST', body: JSON.stringify(payload) });
                  showToast('Calendar event added', 'ok');
                }
                closeEvent();
                await loadAll();
              } catch (err) {
                setEvErr(err);
              } finally {
                setSavingEv(false);
              }
            }}
            style={{ marginBottom: '1rem', display: 'grid', gap: '.65rem' }}
          >
            <div className="row">
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="calendarmanagepage-event-title">Event Title (required)</label>
                <input id="calendarmanagepage-event-title" required placeholder="e.g. City Hall Closed — Thanksgiving" value={evForm.title} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, title: value })); }} />
              </div>
              <div className="field" style={{ minWidth: 150 }}>
                <label htmlFor="calendarmanagepage-date">Date (required)</label>
                <input id="calendarmanagepage-date" type="date" required value={evForm.event_date} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, event_date: value })); }} />
              </div>
              <div className="field" style={{ minWidth: 160 }}>
                <label htmlFor="calendarmanagepage-category">Category</label>
                <select id="calendarmanagepage-category" value={evForm.category} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, category: value })); }}>
                  <option value="Community Event">Community Event</option>
                  <option value="Holiday / Closure">Holiday / Closure</option>
                  <option value="Public Works">Public Works</option>
                  <option value="Public Hearing">Public Hearing</option>
                  <option value="Other">Other</option>
                </select>
              </div>
            </div>
            <div className="row">
              <EventTimeField id="calendarmanagepage-start-time" label="Start Time" value={evForm.start_time} onChange={(v) => setEvForm(f => ({ ...f, start_time: v }))} />
              <EventTimeField id="calendarmanagepage-end-time" label="End Time" value={evForm.end_time} onChange={(v) => setEvForm(f => ({ ...f, end_time: v }))} />
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="calendarmanagepage-location">Location</label>
                <input id="calendarmanagepage-location" placeholder="e.g. Community Center" value={evForm.location} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, location: value })); }} />
              </div>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="calendarmanagepage-notes-description">Notes / Description</label>
                <input id="calendarmanagepage-notes-description" value={evForm.description} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, description: value })); }} />
              </div>
            </div>
            <FormError error={evErr} fields={{ title: 'calendarmanagepage-event-title', event_date: 'calendarmanagepage-date', category: 'calendarmanagepage-category', start_time: 'calendarmanagepage-start-time', end_time: 'calendarmanagepage-end-time', location: 'calendarmanagepage-location', description: 'calendarmanagepage-notes-description' }} />
            <div className="actions" style={{ alignItems: 'center' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', marginRight: '.5rem' }}>
                <input type="checkbox" checked={!!evForm.is_public} onChange={(e) => { const { checked } = e.target; setEvForm(f => ({ ...f, is_public: checked })); }} />
                Public Event
              </label>
              <BusyButton type="submit" className="btn sm primary" busy={savingEv}>{editingEvId ? 'Save Event' : 'Add Calendar Event'}</BusyButton>
              {editingEvId && (
                <button
                  type="button"
                  className="btn sm"
                  onClick={closeEvent}
                >
                  Cancel Edit
                </button>
              )}
            </div>
          </form>

          {!events.length && (loading || loadError) ? (
            loading && <LoadingSkeleton variant="table" label="Loading events…" />
          ) : !events.length ? (
            <EmptyState>No custom calendar events added yet.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="City events and closures" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="City events and closures">
              <thead>
                <tr><th scope="col">Date</th><th scope="col">Title</th><th scope="col">Category</th><th scope="col">Time / Location</th><th scope="col">Visibility</th><th scope="col">Action</th></tr>
              </thead>
              <tbody>
                {eventsPg.pageItems.map((ev) => (
                  <tr key={ev.id}>
                    <td>{formatDateOnly(ev.event_date)}</td>
                    <td><strong>{ev.title}</strong></td>
                    <td><span className="badge neutral">{ev.category}</span></td>
                    <td className="muted">{[[ev.start_time, ev.end_time].filter(Boolean).map(formatTime12h).join('–'), ev.location].filter(Boolean).join(' · ') || '—'}</td>
                    <td><span className={`badge ${ev.is_public ? 'active' : 'draft'}`}>{ev.is_public ? 'Public' : 'Internal'}</span></td>
                    <td>
                      <RowActions label={`More actions for event ${ev.title}`} focusGroup="event-remove">
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Edit event ${ev.title}`}
                          data-focus-key={`event-edit-${ev.id}`}
                          onClick={() => openEvent(ev)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete event ${ev.title}`}
                          data-focus-group="event-remove"
                          onClick={async (e) => {
                            const restore = holdFocus(e.currentTarget);
                            if (!(await confirmAction(`Delete "${ev.title}" from the calendar?`))) return;
                            await api(`/api/calendar/events/${ev.id}`, { method: 'DELETE' });
                            if (editingEvId === ev.id) closeEvent();
                            await loadAll();
                            announce(`Removed ${ev.title}`);
                            restore();
                          }}
                        >
                          Delete
                        </button>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={eventsPg.page}
              totalPages={eventsPg.totalPages}
              totalItems={eventsPg.totalItems}
              pageSize={eventsPg.pageSize}
              onPageChange={eventsPg.setPage}
              onPageSizeChange={eventsPg.setPageSize}
            />
            </>
          )}
        </div>
      )}

      {editingRes && (
        <ModalDialog
          ariaLabelledBy="edit-res-title"
          onClose={() => { if (!savingRes) { setEditingRes(null); setResErr(null); } }}
          className="modal-backdrop"
        >
          <div className="modal-card sm">
            <ModalHeader id="edit-res-title" onClose={() => { if (!savingRes) { setEditingRes(null); setResErr(null); } }}>Edit Notes &amp; Fee — {editingRes.reservation_number}</ModalHeader>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setSavingRes(true);
                setResErr(null);
                try {
                  await api(`/api/calendar/reservations/${editingRes.id}`, {
                    method: 'PATCH',
                    body: JSON.stringify(changedFields(
                      { fee_amount: editingRes.fee_amount, staff_notes: editingRes.staff_notes },
                      { fee_amount: editingRes.original.fee_amount || '', staff_notes: editingRes.original.staff_notes || '' },
                    )),
                  });
                  showToast(`Updated ${editingRes.reservation_number}`, 'ok');
                  setEditingRes(null);
                  await loadAll();
                } catch (err) {
                  setResErr(err);
                } finally {
                  setSavingRes(false);
                }
              }}
              style={{ display: 'grid', gap: '.75rem' }}
            >
              <div className="field">
                <label htmlFor="res-edit-fee">Fee Amount</label>
                <input id="res-edit-fee" value={editingRes.fee_amount} onChange={(e) => { const { value } = e.target; setEditingRes((f) => ({ ...f, fee_amount: value })); }} placeholder="e.g. $50.00" />
              </div>
              <div className="field">
                <label htmlFor="res-edit-notes">Staff Notes</label>
                <textarea id="res-edit-notes" rows={3} value={editingRes.staff_notes} onChange={(e) => { const { value } = e.target; setEditingRes((f) => ({ ...f, staff_notes: value })); }} />
              </div>
              <FormError error={resErr} fields={{ fee_amount: 'res-edit-fee', staff_notes: 'res-edit-notes' }} />
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <BusyButton type="button" className="btn" busy={savingRes} onClick={() => { setEditingRes(null); setResErr(null); }}>Cancel</BusyButton>
                <BusyButton type="submit" className="btn primary" busy={savingRes}>{savingRes ? 'Saving…' : 'Save'}</BusyButton>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </section>
  );
}
