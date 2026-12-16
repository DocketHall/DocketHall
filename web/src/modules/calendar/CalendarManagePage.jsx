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

import React, { useCallback, useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import ProgramsManageTab from './ProgramsManageTab.jsx';

const CALENDAR_TABS = ['reservations', 'events', 'programs'];

export default function CalendarManagePage({ initialTab = '' }) {
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('calendar-manage', CALENDAR_TABS, 'reservations', initialTab);
  const [reservations, setReservations] = useState([]);
  const [events, setEvents] = useState([]);
  const [programCount, setProgramCount] = useState(0);
  const [statusFilter, setStatusFilter] = useState('all');
  const [editingEvId, setEditingEvId] = useState(null);
  const [editingRes, setEditingRes] = useState(null);
  const [savingRes, setSavingRes] = useState(false);

  const [evForm, setEvForm] = useState({
    title: '',
    event_date: '',
    start_time: '',
    end_time: '',
    location: '',
    category: 'Community Event',
    description: '',
    is_public: true,
  });

  const loadAll = useCallback(async () => {
    const [resList, evList] = await Promise.all([
      api(`/api/calendar/reservations?status=${encodeURIComponent(statusFilter)}`),
      api('/api/calendar/events'),
    ]);
    setReservations(Array.isArray(resList) ? resList : []);
    setEvents(Array.isArray(evList) ? evList : []);
  }, [statusFilter]);

  useEffect(() => {
    loadAll().catch((e) => showToast(e.message, 'error'));
  }, [loadAll, showToast]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {});
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return (
    <section id="section-calendar-manage">
      <h1>Calendar &amp; Facility Reservations</h1>

      <div className="tabs" role="tablist" aria-label="Calendar management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'reservations'} tabIndex={tab === 'reservations' ? 0 : -1} type="button" className={`btn sm${tab === 'reservations' ? ' active' : ''}`} onClick={() => setTab('reservations')}>
          Facility Reservations ({reservations.length})
        </button>
        <button role="tab" aria-selected={tab === 'events'} tabIndex={tab === 'events' ? 0 : -1} type="button" className={`btn sm${tab === 'events' ? ' active' : ''}`} onClick={() => setTab('events')}>
          City Events &amp; Closures ({events.length})
        </button>
        <button role="tab" aria-selected={tab === 'programs'} tabIndex={tab === 'programs' ? 0 : -1} type="button" className={`btn sm${tab === 'programs' ? ' active' : ''}`} onClick={() => setTab('programs')}>
          Programs &amp; Activities ({programCount})
        </button>
      </div>

      {tab === 'programs' ? (
        <ProgramsManageTab onCountChange={setProgramCount} />
      ) : tab === 'reservations' ? (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem' }}>
            <h2 style={{ margin: 0 }}>Reservation Requests</h2>
            <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: 'auto' }}>
              <option value="all">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="declined">Declined</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>
          {!reservations.length ? (
            <p className="muted" style={{ margin: 0 }}>No facility reservations found.</p>
          ) : (
            <div role="region" aria-label="Reservation Requests" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="Reservation Requests">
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
                {reservations.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.reservation_number}</strong></td>
                    <td>
                      <div><strong>{r.facility_name}</strong></div>
                      {r.event_title && <div className="muted" style={{ fontSize: '.82rem' }}>{r.event_title}</div>}
                      {r.notes && <div className="muted" style={{ fontSize: '.78rem' }}>Note: {r.notes}</div>}
                      {r.staff_notes && <div style={{ fontSize: '.78rem', color: '#0369a1' }}>Staff: {r.staff_notes}</div>}
                    </td>
                    <td>
                      <div>{r.event_date}</div>
                      <div className="muted" style={{ fontSize: '.8rem' }}>
                        {r.rental_mode === 'hourly' && r.start_time && r.end_time
                          ? `${r.start_time}–${r.end_time} (Hourly)`
                          : 'Full Day (24hrs)'}
                      </div>
                    </td>
                    <td>
                      <div>{r.requester_name}</div>
                      <div className="muted" style={{ fontSize: '.82rem' }}>
                        {[r.requester_email, r.requester_phone].filter(Boolean).join(' · ') || '—'}
                      </div>
                    </td>
                    <td>
                      <div>{r.fee_amount}</div>
                      <select
                        aria-label={`Payment status for ${r.reservation_number}`}
                        value={r.payment_status}
                        style={{ width: 'auto', fontSize: '.78rem', padding: '2px 5px', marginTop: 2 }}
                        onChange={async (e) => {
                          await api(`/api/calendar/reservations/${r.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ payment_status: e.target.value }),
                          });
                          showToast('Payment status updated', 'ok');
                          await loadAll();
                        }}
                      >
                        <option value="unpaid">Unpaid</option>
                        <option value="paid">Paid</option>
                        <option value="waived">Waived</option>
                      </select>
                    </td>
                    <td>
                      <span className={`badge ${r.status === 'approved' ? 'active' : r.status === 'pending' ? 'draft' : 'disabled'}`}>
                        {r.status}
                      </span>
                    </td>
                    <td>
                      <div className="actions">
                        {r.status !== 'approved' && (
                          <button
                            type="button"
                            className="btn sm primary"
                            aria-label={`Approve reservation ${r.reservation_number}`}
                            onClick={async () => {
                              try {
                                await api(`/api/calendar/reservations/${r.id}`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ status: 'approved' }),
                                });
                                showToast(`${r.reservation_number} approved`, 'ok');
                                await loadAll();
                              } catch (err) {
                                showToast(err.message, 'error');
                              }
                            }}
                          >
                            Approve
                          </button>
                        )}
                        {r.status === 'pending' && (
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Decline reservation ${r.reservation_number}`}
                            onClick={async () => {
                              await api(`/api/calendar/reservations/${r.id}`, {
                                method: 'PATCH',
                                body: JSON.stringify({ status: 'declined' }),
                              });
                              showToast(`${r.reservation_number} declined`, 'ok');
                              await loadAll();
                            }}
                          >
                            Decline
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Edit Notes/Fee for reservation ${r.reservation_number}`}
                          onClick={() => setEditingRes({
                            id: r.id,
                            reservation_number: r.reservation_number,
                            fee_amount: r.fee_amount || '',
                            staff_notes: r.staff_notes || '',
                          })}
                        >
                          Edit Notes/Fee
                        </button>
                        {r.status !== 'cancelled' && (
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Cancel reservation ${r.reservation_number}`}
                            onClick={async () => {
                              await api(`/api/calendar/reservations/${r.id}`, {
                                method: 'PATCH',
                                body: JSON.stringify({ status: 'cancelled' }),
                              });
                              showToast(`${r.reservation_number} cancelled`, 'ok');
                              await loadAll();
                            }}
                          >
                            Cancel
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete reservation ${r.reservation_number}`}
                          onClick={async () => {
                            if (!(await confirmAction(`Delete reservation ${r.reservation_number}?`))) return;
                            await api(`/api/calendar/reservations/${r.id}`, { method: 'DELETE' });
                            await loadAll();
                          }}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </div>
      ) : (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>City Events, Holidays &amp; Closures</h2>
          <p className="muted" style={{ marginTop: 0 }}>
            Finalized council/board meetings appear on the Public Calendar automatically. Add community events, holidays, or public works notices below.
          </p>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                if (editingEvId) {
                  await api(`/api/calendar/events/${editingEvId}`, {
                    method: 'PATCH',
                    body: JSON.stringify(evForm),
                  });
                  showToast('Calendar event updated', 'ok');
                } else {
                  await api('/api/calendar/events', {
                    method: 'POST',
                    body: JSON.stringify(evForm),
                  });
                  showToast('Calendar event added', 'ok');
                }
                setEditingEvId(null);
                setEvForm({
                  title: '',
                  event_date: '',
                  start_time: '',
                  end_time: '',
                  location: '',
                  category: 'Community Event',
                  description: '',
                  is_public: true,
                });
                await loadAll();
              } catch (err) {
                showToast(err.message, 'error');
              }
            }}
            style={{ marginBottom: '1rem', display: 'grid', gap: '.65rem' }}
          >
            <div className="row">
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="calendarmanagepage-event-title">Event Title *</label>
                <input id="calendarmanagepage-event-title" required placeholder="e.g. City Hall Closed — Thanksgiving" value={evForm.title} onChange={(e) => setEvForm(f => ({ ...f, title: e.target.value }))} />
              </div>
              <div className="field" style={{ minWidth: 150 }}>
                <label htmlFor="calendarmanagepage-date">Date *</label>
                <input id="calendarmanagepage-date" type="date" required value={evForm.event_date} onChange={(e) => setEvForm(f => ({ ...f, event_date: e.target.value }))} />
              </div>
              <div className="field" style={{ minWidth: 160 }}>
                <label htmlFor="calendarmanagepage-category">Category</label>
                <select id="calendarmanagepage-category" value={evForm.category} onChange={(e) => setEvForm(f => ({ ...f, category: e.target.value }))}>
                  <option value="Community Event">Community Event</option>
                  <option value="Holiday / Closure">Holiday / Closure</option>
                  <option value="Public Works">Public Works</option>
                  <option value="Public Hearing">Public Hearing</option>
                  <option value="Other">Other</option>
                </select>
              </div>
            </div>
            <div className="row">
              <div className="field" style={{ minWidth: 120 }}>
                <label htmlFor="calendarmanagepage-start-time">Start Time</label>
                <input id="calendarmanagepage-start-time" placeholder="e.g. 9:00 AM" value={evForm.start_time} onChange={(e) => setEvForm(f => ({ ...f, start_time: e.target.value }))} />
              </div>
              <div className="field" style={{ minWidth: 120 }}>
                <label htmlFor="calendarmanagepage-end-time">End Time</label>
                <input id="calendarmanagepage-end-time" placeholder="e.g. 5:00 PM" value={evForm.end_time} onChange={(e) => setEvForm(f => ({ ...f, end_time: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="calendarmanagepage-location">Location</label>
                <input id="calendarmanagepage-location" placeholder="e.g. Community Center" value={evForm.location} onChange={(e) => setEvForm(f => ({ ...f, location: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="calendarmanagepage-notes-description">Notes / Description</label>
                <input id="calendarmanagepage-notes-description" value={evForm.description} onChange={(e) => setEvForm(f => ({ ...f, description: e.target.value }))} />
              </div>
            </div>
            <div className="actions" style={{ alignItems: 'center' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', marginRight: '.5rem' }}>
                <input type="checkbox" checked={!!evForm.is_public} onChange={(e) => setEvForm(f => ({ ...f, is_public: e.target.checked }))} />
                Public Event
              </label>
              <button type="submit" className="btn sm primary">{editingEvId ? 'Save Event' : 'Add Calendar Event'}</button>
              {editingEvId && (
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => {
                    setEditingEvId(null);
                    setEvForm({ title: '', event_date: '', start_time: '', end_time: '', location: '', category: 'Community Event', description: '', is_public: true });
                  }}
                >
                  Cancel Edit
                </button>
              )}
            </div>
          </form>

          {!events.length ? (
            <p className="muted" style={{ margin: 0 }}>No custom calendar events added yet.</p>
          ) : (
            <div role="region" aria-label="City events and closures" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="City events and closures">
              <thead>
                <tr><th scope="col">Date</th><th scope="col">Title</th><th scope="col">Category</th><th scope="col">Time / Location</th><th scope="col">Visibility</th><th scope="col">Action</th></tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td>{ev.event_date}</td>
                    <td><strong>{ev.title}</strong></td>
                    <td><span className="badge draft">{ev.category}</span></td>
                    <td className="muted">{[[ev.start_time, ev.end_time].filter(Boolean).join('–'), ev.location].filter(Boolean).join(' · ') || '—'}</td>
                    <td><span className={`badge ${ev.is_public ? 'active' : 'draft'}`}>{ev.is_public ? 'Public' : 'Internal'}</span></td>
                    <td>
                      <div className="actions">
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Edit event ${ev.title}`}
                          onClick={() => {
                            setEditingEvId(ev.id);
                            setEvForm({
                              title: ev.title || '',
                              event_date: ev.event_date || '',
                              start_time: ev.start_time || '',
                              end_time: ev.end_time || '',
                              location: ev.location || '',
                              category: ev.category || 'Community Event',
                              description: ev.description || '',
                              is_public: ev.is_public !== false,
                            });
                          }}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Remove event ${ev.title}`}
                          onClick={async () => {
                            await api(`/api/calendar/events/${ev.id}`, { method: 'DELETE' });
                            await loadAll();
                          }}
                        >
                          Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </div>
      )}

      {editingRes && (
        <ModalDialog
          ariaLabelledBy="edit-res-title"
          onClose={() => { if (!savingRes) setEditingRes(null); }}
          style={{
            position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem', zIndex: 1000,
          }}
        >
          <div className="card" style={{ width: '100%', maxWidth: '460px', margin: 0 }}>
            <h2 id="edit-res-title" style={{ marginTop: 0 }}>Edit Notes &amp; Fee — {editingRes.reservation_number}</h2>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setSavingRes(true);
                try {
                  await api(`/api/calendar/reservations/${editingRes.id}`, {
                    method: 'PATCH',
                    body: JSON.stringify({ fee_amount: editingRes.fee_amount, staff_notes: editingRes.staff_notes }),
                  });
                  showToast(`Updated ${editingRes.reservation_number}`, 'ok');
                  setEditingRes(null);
                  await loadAll();
                } catch (err) {
                  showToast(err.message || 'Failed to update reservation', 'error');
                } finally {
                  setSavingRes(false);
                }
              }}
              style={{ display: 'grid', gap: '.75rem' }}
            >
              <div className="field">
                <label htmlFor="res-edit-fee">Fee Amount</label>
                <input id="res-edit-fee" value={editingRes.fee_amount} onChange={(e) => setEditingRes((f) => ({ ...f, fee_amount: e.target.value }))} placeholder="e.g. $50.00" />
              </div>
              <div className="field">
                <label htmlFor="res-edit-notes">Staff Notes</label>
                <textarea id="res-edit-notes" rows={3} value={editingRes.staff_notes} onChange={(e) => setEditingRes((f) => ({ ...f, staff_notes: e.target.value }))} />
              </div>
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn" disabled={savingRes} onClick={() => setEditingRes(null)}>Cancel</button>
                <button type="submit" className="btn primary" disabled={savingRes}>{savingRes ? 'Saving…' : 'Save'}</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </section>
  );
}
