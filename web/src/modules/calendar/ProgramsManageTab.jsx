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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';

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
  capacity: 20,
  fee_amount: '$0.00',
  description: '',
  status: 'open',
  is_public: true,
};

export default function ProgramsManageTab({ onCountChange }) {
  const showToast = useToast();
  const [programs, setPrograms] = useState([]);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const [rosterProg, setRosterProg] = useState(null);
  const [roster, setRoster] = useState([]);
  const [loadingRoster, setLoadingRoster] = useState(false);

  const loadPrograms = useCallback(async () => {
    const list = await api('/api/calendar/programs');
    const arr = Array.isArray(list) ? list : [];
    setPrograms(arr);
    onCountChange?.(arr.length);
  }, [onCountChange]);

  useEffect(() => {
    loadPrograms().catch((e) => showToast(e.message, 'error'));
  }, [loadPrograms, showToast]);

  async function saveProgram(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { ...form, capacity: Number(form.capacity || 0) };
      if (editingId) {
        await api(`/api/calendar/programs/${editingId}`, { method: 'PATCH', body: JSON.stringify(payload) });
        showToast('Program updated', 'ok');
      } else {
        await api('/api/calendar/programs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Program created', 'ok');
      }
      setEditingId(null);
      setForm(EMPTY_FORM);
      await loadPrograms();
    } catch (err) {
      showToast(err.message || 'Failed to save program', 'error');
    } finally {
      setSaving(false);
    }
  }

  function startEdit(p) {
    setEditingId(p.id);
    setForm({
      title: p.title || '',
      category: p.category || 'Recreation',
      age_group: p.age_group || '',
      instructor: p.instructor || '',
      location: p.location || '',
      schedule_summary: p.schedule_summary || '',
      start_date: p.start_date || '',
      end_date: p.end_date || '',
      registration_deadline: p.registration_deadline || '',
      capacity: p.capacity ?? 20,
      fee_amount: p.fee_amount || '$0.00',
      description: p.description || '',
      status: p.status || 'open',
      is_public: p.is_public !== false,
    });
  }

  async function deleteProgram(p) {
    if (!(await confirmAction(`Delete program "${p.title}" and all its registrations?`))) return;
    try {
      await api(`/api/calendar/programs/${p.id}`, { method: 'DELETE' });
      showToast('Program deleted', 'ok');
      if (rosterProg?.id === p.id) setRosterProg(null);
      await loadPrograms();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function openRoster(p) {
    setRosterProg(p);
    setLoadingRoster(true);
    try {
      const rows = await api(`/api/calendar/programs/${p.id}/registrations`);
      setRoster(Array.isArray(rows) ? rows : []);
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setLoadingRoster(false);
    }
  }

  async function updateRegistration(reg, patch) {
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
      if (rosterProg) await openRoster(rosterProg);
      await loadPrograms();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>{editingId ? 'Edit Program / Activity' : 'Create Program / Activity'}</h2>
        <form onSubmit={saveProgram} style={{ display: 'grid', gap: '.65rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.65rem' }}>
            <div>
              <label htmlFor="programsmanagetab-program-title" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Program Title *</label>
              <input id="programsmanagetab-program-title" style={{ width: '100%' }} required value={form.title} onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))} placeholder="e.g. Youth Soccer Clinic" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-category" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Category</label>
              <select id="programsmanagetab-category" style={{ width: '100%' }} value={form.category} onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}>
                <option value="Recreation">Recreation</option>
                <option value="Youth Sports">Youth Sports</option>
                <option value="Fitness">Fitness</option>
                <option value="Arts & Crafts">Arts &amp; Crafts</option>
                <option value="Aquatics">Aquatics</option>
                <option value="Camp">Camp</option>
                <option value="Community Class">Community Class</option>
              </select>
            </div>
            <div>
              <label htmlFor="programsmanagetab-age-group" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Age Group</label>
              <input id="programsmanagetab-age-group" style={{ width: '100%' }} value={form.age_group} onChange={(e) => setForm((f) => ({ ...f, age_group: e.target.value }))} placeholder="e.g. Ages 6-12" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-location" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Location</label>
              <input id="programsmanagetab-location" style={{ width: '100%' }} value={form.location} onChange={(e) => setForm((f) => ({ ...f, location: e.target.value }))} placeholder="e.g. North Park Field A" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-instructor" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Instructor</label>
              <input id="programsmanagetab-instructor" style={{ width: '100%' }} value={form.instructor} onChange={(e) => setForm((f) => ({ ...f, instructor: e.target.value }))} placeholder="Instructor name" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-schedule-summary" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Schedule Summary</label>
              <input id="programsmanagetab-schedule-summary" style={{ width: '100%' }} value={form.schedule_summary} onChange={(e) => setForm((f) => ({ ...f, schedule_summary: e.target.value }))} placeholder="e.g. Sat 9:00 AM - 11:00 AM" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-start-date" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Start Date *</label>
              <input id="programsmanagetab-start-date" style={{ width: '100%' }} type="date" required value={form.start_date} onChange={(e) => setForm((f) => ({ ...f, start_date: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-end-date" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>End Date</label>
              <input id="programsmanagetab-end-date" style={{ width: '100%' }} type="date" value={form.end_date} onChange={(e) => setForm((f) => ({ ...f, end_date: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-registration-deadline" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Registration Deadline</label>
              <input id="programsmanagetab-registration-deadline" style={{ width: '100%' }} type="date" value={form.registration_deadline} onChange={(e) => setForm((f) => ({ ...f, registration_deadline: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-capacity-0-unlimited" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Capacity (0 = unlimited)</label>
              <input id="programsmanagetab-capacity-0-unlimited" style={{ width: '100%' }} type="number" min={0} max={10000} value={form.capacity} onChange={(e) => setForm((f) => ({ ...f, capacity: e.target.value }))} />
            </div>
            <div>
              <label htmlFor="programsmanagetab-fee-amount" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Fee Amount</label>
              <input id="programsmanagetab-fee-amount" style={{ width: '100%' }} value={form.fee_amount} onChange={(e) => setForm((f) => ({ ...f, fee_amount: e.target.value }))} placeholder="$25.00" />
            </div>
            <div>
              <label htmlFor="programsmanagetab-status" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Status</label>
              <select id="programsmanagetab-status" style={{ width: '100%' }} value={form.status} onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}>
                <option value="open">Open</option>
                <option value="closed">Closed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="programsmanagetab-description" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Description</label>
            <textarea id="programsmanagetab-description" style={{ width: '100%' }} rows={2} value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} placeholder="Details, equipment needed, etc." />
          </div>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontSize: '.88rem' }}>
            <input type="checkbox" checked={!!form.is_public} onChange={(e) => setForm((f) => ({ ...f, is_public: e.target.checked }))} />
            Visible on public calendar &amp; recreation portal
          </label>
          <div className="actions">
            <button type="submit" className="btn sm primary" disabled={saving}>
              {saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Create Program')}
            </button>
            {editingId && (
              <button type="button" className="btn sm" onClick={() => { setEditingId(null); setForm(EMPTY_FORM); }}>
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Programs &amp; Activities ({programs.length})</h2>
        {!programs.length ? (
          <p className="muted">No programs created yet.</p>
        ) : (
          <div role="region" aria-label="Programs & Activities" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="Programs & Activities" className="table" style={{ width: '100%' }}>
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
                {programs.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <strong>{p.title}</strong>
                      <div className="muted" style={{ fontSize: '.78rem' }}>
                        {p.category}{p.age_group ? ` · ${p.age_group}` : ''}{p.location ? ` · ${p.location}` : ''}
                      </div>
                    </td>
                    <td style={{ fontSize: '.84rem' }}>
                      <div>{p.start_date}{p.end_date ? ` → ${p.end_date}` : ''}</div>
                      {p.schedule_summary && <div className="muted" style={{ fontSize: '.78rem' }}>{p.schedule_summary}</div>}
                    </td>
                    <td style={{ fontSize: '.84rem', whiteSpace: 'nowrap' }}>
                      <strong>{p.enrolled_count}</strong> / {p.capacity > 0 ? p.capacity : '∞'}
                      {p.waitlist_count > 0 && <div className="muted" style={{ fontSize: '.76rem' }}>Waitlist: {p.waitlist_count}</div>}
                    </td>
                    <td style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{p.fee_amount}</td>
                    <td><span className={`badge ${p.status === 'open' ? 'active' : 'draft'}`}>{p.status}</span></td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <div style={{ display: 'flex', gap: '.35rem', flexWrap: 'wrap' }}>
                        <button type="button" className="btn sm primary" onClick={() => openRoster(p)}>
                          Roster ({p.enrolled_count + p.waitlist_count})
                        </button>
                        <button type="button" className="btn sm" aria-label={`Edit program ${p.title || p.name}`} onClick={() => startEdit(p)}>Edit</button>
                        <button type="button" className="btn sm danger" aria-label={`Delete program ${p.title || p.name}`} onClick={() => deleteProgram(p)}>Delete</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {rosterProg && (
        <div className="card">
          <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem', marginBottom: '.75rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>Roster: {rosterProg.title}</h2>
              <div className="muted" style={{ fontSize: '.84rem' }}>
                Cancelling a confirmed participant automatically promotes the next waitlisted registrant.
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
              <button type="button" className="btn sm" onClick={() => setRosterProg(null)}>Close</button>
            </div>
          </div>

          {loadingRoster ? (
            <p className="muted">Loading roster…</p>
          ) : roster.length === 0 ? (
            <p className="muted">No registrations yet.</p>
          ) : (
            <div role="region" aria-label="Program roster" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="Roster" className="table" style={{ width: '100%' }}>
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
                  {roster.map((r) => (
                    <tr key={r.id}>
                      <td style={{ fontFamily: 'monospace', fontSize: '.8rem', whiteSpace: 'nowrap' }}>{r.registration_number}</td>
                      <td>
                        <strong>{r.participant_name}</strong>{r.participant_age ? ` (${r.participant_age})` : ''}
                        {r.guardian_name && <div className="muted" style={{ fontSize: '.78rem' }}>Guardian: {r.guardian_name}</div>}
                        {r.emergency_contact && <div className="muted" style={{ fontSize: '.76rem' }}>Emergency: {r.emergency_contact}</div>}
                      </td>
                      <td style={{ fontSize: '.82rem' }}>
                        {r.contact_email && <div>{r.contact_email}</div>}
                        {r.contact_phone && <div className="muted">{r.contact_phone}</div>}
                      </td>
                      <td>
                        <select
                          aria-label={`Status for ${r.participant_name}`}
                          value={r.status}
                          onChange={(e) => updateRegistration(r, { status: e.target.value })}
                          style={{ width: 'auto' }}
                        >
                          <option value="confirmed">Confirmed</option>
                          <option value="waitlisted">Waitlisted</option>
                          <option value="cancelled">Cancelled</option>
                        </select>
                      </td>
                      <td>
                        <select
                          aria-label={`Payment status for ${r.participant_name}`}
                          value={r.payment_status}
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
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
