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

import React, { useCallback, useMemo, useRef, useState } from 'react';
import { useEditAddress } from '../../core/useEditAddress.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { api, formatDate, formatDateOnly } from '../../core/api.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { changedFields, formPayload } from '../../core/formFields.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import PageLinks from '../../core/PageLinks.jsx';
import { programSlug, reservePath } from '../../core/reservePaths.js';
import { useLoad } from '../../core/useLoad.js';
import RowActions from '../../core/RowActions.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';

const EMPTY_FORM = {
  title: '',
  category: 'Recreation',
  age_group: '',
  instructor: '',
  location: '',
  schedule_summary: '',
  start_date: '',
  end_date: '',
  registration_deadline: '',
  capacity: '20',
  no_limit: false,
  fee_amount: '$0.00',
  description: '',
  status: 'open',
  is_public: true,
};

const PROGRAM_CATEGORIES = ['Recreation', 'Youth Sports', 'Fitness', 'Arts & Crafts', 'Aquatics', 'Camp', 'Community Class'];

// The server stores "no limit" as a capacity of 0. Staff choose it with a checkbox, so an
// emptied number can never open unlimited registration by accident.
function toForm(p) {
  return /** @type {typeof EMPTY_FORM} */ ({ ...formPayload(EMPTY_FORM, p), no_limit: !(p.capacity > 0), capacity: p.capacity > 0 ? String(p.capacity) : '' });
}

function toPayload(form) {
  const { no_limit: noLimit, ...payload } = formPayload(EMPTY_FORM, form);
  return { ...payload, capacity: noLimit ? 0 : Number(payload.capacity) };
}

export default function ProgramsManageTab({ onCountChange }) {
  const showToast = useToast();
  const [programs, setPrograms] = useState([]);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const [rosterProg, setRosterProg] = useState(null);
  const [roster, setRoster] = useState([]);
  const [loadingRoster, setLoadingRoster] = useState(false);
  const [rosterError, setRosterError] = useState('');
  const [busyRegId, setBusyRegId] = useState(null);
  const [saveErr, setSaveErr] = useState(null);
  const formHeadingRef = useViewFocus(editingId);
  const rosterHeadingRef = useViewFocus(rosterProg?.id);
  usePageTitle(rosterProg ? `Roster: ${rosterProg.title}` : editingId ? `Edit: ${form.title}` : '');
  // The program as it was opened, so that saving sends only what was changed.
  const openedRef = useRef(null);
  const rosterSeqRef = useRef(0);
  const rosterPg = usePagination(roster, 50);
  const programsPg = usePagination(programs, 25);
  const categories = useMemo(
    () => (PROGRAM_CATEGORIES.includes(form.category) ? PROGRAM_CATEGORIES : [form.category, ...PROGRAM_CATEGORIES]),
    [form.category],
  );

  const fetchPrograms = useCallback(async () => {
    const arr = await fetchAllPages('/api/calendar/programs');
    setPrograms(arr);
    onCountChange?.(arr.length);
  }, [onCountChange]);
  const { loading, loadError, reload: loadPrograms } = useLoad(fetchPrograms, 'Programs could not be loaded', { quiet: true });


  function closeEditor() {
    openedRef.current = null;
    setEditingId(null);
    setForm(EMPTY_FORM);
    setSaveErr(null);
  }

  async function saveProgram(e) {
    e.preventDefault();
    if (saving) return;
    if (!form.no_limit && !(Number(form.capacity) >= 1)) {
      setSaveErr({ message: 'Enter a capacity of at least 1, or choose "No limit"', detail: [{ loc: ['body', 'capacity'], msg: 'Required' }] });
      return;
    }
    setSaving(true);
    setSaveErr(null);
    try {
      const payload = toPayload(form);
      if (editingId) {
        const changes = changedFields(payload, toPayload(toForm(openedRef.current)));
        const res = Object.keys(changes).length
          ? await api(`/api/calendar/programs/${editingId}`, { method: 'PATCH', body: JSON.stringify(changes) })
          : null;
        const promoted = res?.promoted_registration_numbers || [];
        showToast(
          promoted.length ? `Program updated. Confirmed from the waitlist: ${promoted.join(', ')}` : 'Program updated',
          'ok',
        );
        if (promoted.length && rosterProg?.id === editingId) loadRoster(editingId);
      } else {
        await api('/api/calendar/programs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Program created', 'ok');
      }
      closeEditor();
      await loadPrograms();
    } catch (err) {
      setSaveErr(err);
    } finally {
      setSaving(false);
    }
  }

  function startEdit(p) {
    openedRef.current = p;
    setEditingId(p.id);
    setForm(toForm(p));
  }

  useEditAddress('program', { rows: programs, editingId, open: startEdit, close: closeEditor });

  async function deleteProgram(p) {
    const restore = holdFocus();
    if (!(await confirmAction(`Delete program "${p.title}" and all its registrations?`))) return;
    try {
      await api(`/api/calendar/programs/${p.id}`, { method: 'DELETE' });
      showToast('Program deleted', 'ok');
      if (rosterProg?.id === p.id) setRosterProg(null);
      if (editingId === p.id) closeEditor();
      await loadPrograms();
      restore();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function loadRoster(programId) {
    const seq = ++rosterSeqRef.current;
    setLoadingRoster(true);
    setRosterError('');
    try {
      const rows = await fetchAllPages(`/api/calendar/programs/${programId}/registrations`);
      if (seq === rosterSeqRef.current) setRoster(rows);
    } catch (err) {
      if (seq !== rosterSeqRef.current) return;
      setRoster([]);
      setRosterError(err.message || 'The roster could not be loaded');
    } finally {
      if (seq === rosterSeqRef.current) setLoadingRoster(false);
    }
  }

  function openRoster(p) {
    // Never show one program's participants under another program's name.
    setRoster([]);
    rosterPg.setPage(1);
    setRosterProg(p);
    loadRoster(p.id);
  }

  async function updateRegistration(reg, patch) {
    if (busyRegId) return;
    const restore = holdFocus();
    setBusyRegId(reg.id);
    try {
      const res = await api(`/api/calendar/programs/registrations/${reg.id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });
      if (res.promoted_registration_number) {
        showToast(`Updated & auto-promoted ${res.promoted_registration_number} from waitlist`, 'ok');
      } else {
        showToast('Registration updated', 'ok');
      }
      if (rosterProg) await loadRoster(rosterProg.id);
      await loadPrograms();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusyRegId(null);
      restore();
    }
  }

  // The list keeps showing the saved status until the change is agreed to and saved.
  async function changeStatus(reg, status) {
    if (busyRegId) return;
    const losesPlace = reg.status === 'confirmed' && status !== 'confirmed';
    const waiting = losesPlace && rosterProg.status !== 'cancelled'
      ? ' The next person on the waitlist, if there is one, gets the place and is emailed at once.' : '';
    const what = {
      confirmed: 'They get a place in the program.',
      waitlisted: `They move to the waitlist.${waiting}`,
      cancelled: `Their registration ends.${waiting}`,
    }[status];
    const agreed = await confirmAction({
      title: `Change ${reg.participant_name} to ${status}?`,
      message: `${reg.registration_number}, ${rosterProg.title}. ${what} ${reg.participant_name} is not emailed about this change.${
        status === 'cancelled' && reg.payment_status === 'paid' ? ' The fee is marked paid, and this does not refund it.' : ''}`,
      confirmLabel: 'Change Status',
      cancelLabel: 'Go Back',
      danger: losesPlace || status === 'cancelled',
    });
    if (agreed) await updateRegistration(reg, { status });
  }

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div className="card">
        <h2 ref={formHeadingRef} tabIndex={-1} style={{ marginTop: 0 }}>{editingId ? 'Edit Program / Activity' : 'Create Program / Activity'}</h2>
        <form onSubmit={saveProgram} style={{ display: 'grid', gap: '.65rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: '.65rem' }}>
            <div>
              <label htmlFor="programsmanagetab-program-title" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Program Title (required)</label>
              <input id="programsmanagetab-program-title" style={{ width: '100%' }} required value={form.title} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, title: value })); }} placeholder="e.g. Youth Soccer Clinic" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-category" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Category</label>
              <select id="programsmanagetab-category" style={{ width: '100%' }} value={form.category} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, category: value })); }}>
                {categories.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="programsmanagetab-age-group" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Age Group</label>
              <input id="programsmanagetab-age-group" style={{ width: '100%' }} value={form.age_group} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, age_group: value })); }} placeholder="e.g. Ages 6-12" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-location" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Location</label>
              <input id="programsmanagetab-location" style={{ width: '100%' }} value={form.location} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, location: value })); }} placeholder="e.g. North Park Field A" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-instructor" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Instructor</label>
              <input id="programsmanagetab-instructor" style={{ width: '100%' }} value={form.instructor} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, instructor: value })); }} placeholder="Instructor name" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-schedule-summary" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Schedule Summary</label>
              <input id="programsmanagetab-schedule-summary" style={{ width: '100%' }} value={form.schedule_summary} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, schedule_summary: value })); }} placeholder="e.g. Sat 9:00 AM - 11:00 AM" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-start-date" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Start Date (required)</label>
              <input id="programsmanagetab-start-date" style={{ width: '100%' }} type="date" required value={form.start_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, start_date: value })); }} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-end-date" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>End Date</label>
              <input id="programsmanagetab-end-date" style={{ width: '100%' }} type="date" value={form.end_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, end_date: value })); }} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-registration-deadline" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Registration Deadline</label>
              <input id="programsmanagetab-registration-deadline" style={{ width: '100%' }} type="date" value={form.registration_deadline} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, registration_deadline: value })); }} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-capacity" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Capacity (required unless no limit)</label>
              <input id="programsmanagetab-capacity" style={{ width: '100%' }} type="number" min={1} max={10000} required={!form.no_limit} disabled={form.no_limit} value={form.no_limit ? '' : form.capacity} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, capacity: value })); }} />
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.82rem', marginTop: '.25rem' }}>
                <input type="checkbox" style={{ width: 'auto' }} checked={form.no_limit} onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, no_limit: checked })); }} />
                No limit
              </label>
            </div>
            <div>
              <label htmlFor="programsmanagetab-fee-amount" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Fee Amount</label>
              <input id="programsmanagetab-fee-amount" style={{ width: '100%' }} value={form.fee_amount} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, fee_amount: value })); }} placeholder="$25.00" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-status" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Status</label>
              <select id="programsmanagetab-status" style={{ width: '100%' }} value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
                <option value="open">Open</option>
                <option value="closed">Closed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="programsmanagetab-description" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Description</label>
            <textarea id="programsmanagetab-description" style={{ width: '100%' }} rows={2} value={form.description} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, description: value })); }} placeholder="Details, equipment needed, etc." />
          </div>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontSize: '.88rem' }}>
            <input type="checkbox" checked={!!form.is_public} onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_public: checked })); }} />
            Visible on public calendar &amp; recreation portal
          </label>
          <FormError error={saveErr} fields={{ title: 'programsmanagetab-program-title', category: 'programsmanagetab-category', age_group: 'programsmanagetab-age-group', location: 'programsmanagetab-location', instructor: 'programsmanagetab-instructor', schedule_summary: 'programsmanagetab-schedule-summary', start_date: 'programsmanagetab-start-date', end_date: 'programsmanagetab-end-date', registration_deadline: 'programsmanagetab-registration-deadline', capacity: 'programsmanagetab-capacity', fee_amount: 'programsmanagetab-fee-amount', status: 'programsmanagetab-status', description: 'programsmanagetab-description' }} />
          <div className="actions">
            <BusyButton type="submit" className="btn sm primary" busy={saving}>
              {saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Create Program')}
            </BusyButton>
            {editingId && (
              <button type="button" className="btn sm" onClick={closeEditor}>
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Programs &amp; Activities ({programs.length})</h2>
        {loadError && (
          <div role="alert" className="error-msg">
            Programs could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={loadPrograms}>Try Again</button>
          </div>
        )}
        {!programs.length ? (
          !loadError && <LiveStatus className="muted">{loading ? 'Loading programs…' : 'No programs created yet.'}</LiveStatus>
        ) : (
          <>
          <div role="region" aria-label="Programs & Activities" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Programs & Activities" className="table" style={{ width: '100%' }}>
              <thead>
                <tr>
                  <th scope="col">Program</th>
                  <th scope="col">Schedule &amp; Dates</th>
                  <th scope="col">Enrollment</th>
                  <th scope="col">Fee</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {programsPg.pageItems.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <strong>{p.title}</strong>
                      <div className="muted" style={{ fontSize: '.78rem' }}>
                        {p.category}{p.age_group ? ` · ${p.age_group}` : ''}{p.location ? ` · ${p.location}` : ''}
                      </div>
                    </td>
                    <td style={{ fontSize: '.84rem' }}>
                      <div>{formatDateOnly(p.start_date)}{p.end_date ? ` → ${formatDateOnly(p.end_date)}` : ''}</div>
                      {p.schedule_summary && <div className="muted" style={{ fontSize: '.78rem' }}>{p.schedule_summary}</div>}
                    </td>
                    <td style={{ fontSize: '.84rem', whiteSpace: 'nowrap' }}>
                      <strong>{p.enrolled_count}</strong> / {p.capacity > 0 ? p.capacity : '∞'}
                      {p.waitlist_count > 0 && <div className="muted" style={{ fontSize: '.76rem' }}>Waitlist: {p.waitlist_count}</div>}
                    </td>
                    <td style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{p.fee_amount}</td>
                    <td><StatusBadge status={p.status} /></td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <RowActions label={`More actions for program ${p.title || p.name}`} focusGroup="program-delete">
                        <button type="button" className="btn sm primary" aria-label={`Roster (${p.enrolled_count + p.waitlist_count}): ${p.title}`} data-focus-key={`roster-${p.id}`} onClick={() => openRoster(p)}>
                          Roster ({p.enrolled_count + p.waitlist_count})
                        </button>
                        <PageLinks path={reservePath(programSlug(p))} name={p.title} />
                        <button type="button" className="btn sm" aria-label={`Edit program ${p.title || p.name}`} data-focus-key={`program-edit-${p.id}`} onClick={() => startEdit(p)}>Edit</button>
                        <button type="button" className="btn sm danger" aria-label={`Delete program ${p.title || p.name}`} data-focus-group="program-delete" onClick={() => deleteProgram(p)}>Delete</button>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
          <Pagination
            page={programsPg.page}
            totalPages={programsPg.totalPages}
            totalItems={programsPg.totalItems}
            pageSize={programsPg.pageSize}
            onPageChange={programsPg.setPage}
            onPageSizeChange={programsPg.setPageSize}
          />
          </>
        )}
      </div>

      {rosterProg && (
        <div className="card">
          <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem', marginBottom: '.75rem' }}>
            <div>
              <h2 ref={rosterHeadingRef} tabIndex={-1} style={{ margin: 0 }}>Roster: {rosterProg.title}</h2>
              <div className="muted" style={{ fontSize: '.84rem' }}>
                Payment changes save at once. Status changes ask first. Cancelling a confirmed participant automatically promotes the next waitlisted registrant.
              </div>
            </div>
            <div style={{ display: 'flex', gap: '.5rem' }}>
              <a
                className="btn sm"
                href={`/api/calendar/programs/${rosterProg.id}/registrations/export`}
                target="_blank"
                rel="noopener noreferrer"
              >
                Export CSV
              <span className="sr-only"> (opens in new tab)</span></a>
              <button type="button" className="btn sm" aria-label={`Close roster: ${rosterProg.title}`} onClick={() => setRosterProg(null)}>Close</button>
            </div>
          </div>

          {rosterError ? (
            <div role="alert" className="error-msg">
              The roster could not be loaded: {rosterError}{' '}
              <button type="button" className="btn sm" onClick={() => loadRoster(rosterProg.id)}>Try Again</button>
            </div>
          ) : loadingRoster && !roster.length ? (
            <LoadingSkeleton variant="table" label="Loading roster…" />
          ) : roster.length === 0 ? (
            <EmptyState>No registrations yet.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="Program roster" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Roster" className="table" style={{ width: '100%' }}>
                <thead>
                  <tr>
                    <th scope="col">Reg #</th>
                    <th scope="col">Participant</th>
                    <th scope="col">Contact</th>
                    <th scope="col">Status</th>
                    <th scope="col">Payment</th>
                  </tr>
                </thead>
                <tbody>
                  {rosterPg.pageItems.map((r) => (
                    <tr key={r.id}>
                      <td style={{ fontFamily: 'monospace', fontSize: '.8rem', whiteSpace: 'nowrap' }}>{r.registration_number}</td>
                      <td>
                        <strong>{r.participant_name}</strong>{r.participant_age ? ` (${r.participant_age})` : ''}
                        {r.guardian_name && <div className="muted" style={{ fontSize: '.78rem' }}>Guardian: {r.guardian_name}</div>}
                        {r.emergency_contact && <div className="muted" style={{ fontSize: '.76rem' }}>Emergency: {r.emergency_contact}</div>}
                        {r.notes && <div style={{ fontSize: '.8rem', whiteSpace: 'pre-wrap' }}><strong>Notes / Allergies:</strong> {r.notes}</div>}
                      </td>
                      <td style={{ fontSize: '.82rem' }}>
                        {r.contact_email && <div>{r.contact_email}</div>}
                        {r.contact_phone && <div className="muted">{r.contact_phone}</div>}
                      </td>
                      <td>
                        <select
                          aria-label={`Status for ${r.participant_name}`}
                          title="Saves when changed"
                          data-focus-key={`reg-status-${r.id}`}
                          value={r.status}
                          aria-disabled={busyRegId === r.id || undefined}
                          onChange={(e) => changeStatus(r, e.target.value)}
                          style={{ width: 'auto' }}
                        >
                          <option value="confirmed">Confirmed</option>
                          <option value="waitlisted">Waitlisted</option>
                          <option value="cancelled">Cancelled</option>
                        </select>
                        {r.hold_expires_at && (
                          <div className="muted" style={{ fontSize: '.78rem', marginTop: '.25rem' }}>
                            Held until {formatDate(r.hold_expires_at)}{' '}
                            <button
                              type="button"
                              className="btn sm"
                              aria-label={`Confirm spot for ${r.participant_name}`}
                              disabled={busyRegId === r.id}
                              onClick={() => updateRegistration(r, { status: 'confirmed' })}
                            >
                              Confirm
                            </button>
                          </div>
                        )}
                      </td>
                      <td>
                        <select
                          aria-label={`Payment status for ${r.participant_name}`}
                          title="Saves when changed"
                          data-focus-key={`reg-pay-${r.id}`}
                          value={r.payment_status}
                          aria-disabled={busyRegId === r.id || undefined}
                          onChange={(e) => updateRegistration(r, { payment_status: e.target.value })}
                          style={{ width: 'auto' }}
                        >
                          <option value="unpaid">Unpaid ({r.fee_amount})</option>
                          <option value="paid">Paid</option>
                          <option value="waived">Waived</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
            </div>
            <Pagination
              page={rosterPg.page}
              totalPages={rosterPg.totalPages}
              totalItems={rosterPg.totalItems}
              pageSize={rosterPg.pageSize}
              onPageChange={rosterPg.setPage}
              onPageSizeChange={rosterPg.setPageSize}
            />
            </>
          )}
        </div>
      )}
    </div>
  );
}
