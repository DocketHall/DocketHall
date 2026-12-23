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
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError, { errorFields } from '../../core/FormError.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import PageLinks from '../../core/PageLinks.jsx';
import { facilitySlug, reservePath } from '../../core/reservePaths.js';
import { useLoad } from '../../core/useLoad.js';
import RowActions from '../../core/RowActions.jsx';

const CALENDAR_NOTIFICATION_EVENTS = [
  {
    key: 'calendar_reservation_requested',
    label: 'New Facility Reservation Request',
    description: 'Triggered when a resident submits a request to reserve a municipal facility.',
  },
  {
    key: 'calendar_program_registration',
    label: 'New Program Registration',
    description: 'Triggered when a resident registers for a recreation program or activity.',
  },
];

const EMPTY_FACILITY = { name: '', daily_fee: '$75.00', hourly_fee: '', deposit_amount: '', capacity: '', description: '', rules: '' };

export default function CalendarPrefsPage() {
  const showToast = useToast();
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const events = CALENDAR_NOTIFICATION_EVENTS.filter(
    (e) => (e.key === 'calendar_reservation_requested' ? rentalsOn : programsOn),
  );
  const [facilities, setFacilities] = useState([]);
  const [form, setForm] = useState(EMPTY_FACILITY);

  const [adding, setAdding] = useState(false);
  const [addErr, setAddErr] = useState(null);
  // Refused fees in the table, by input id.
  const [feeErrors, setFeeErrors] = useState({});

  const fetchFacilities = useCallback(async () => {
    if (!rentalsOn) return;
    const list = await api('/api/calendar/facilities');
    setFacilities(Array.isArray(list) ? list : []);
  }, [rentalsOn]);
  const { loadError, reload: load } = useLoad(fetchFacilities, 'Facilities could not be loaded');

  useEffect(() => {
    const onAiAction = () => load();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [load]);

  const saveFee = async (input, fac, key, label) => {
    const before = fac[key] || '';
    const next = input.value.trim();
    const cell = `facility-${fac.id}-${key}`;
    setFeeErrors((errors) => ({ ...errors, [cell]: '' }));
    if (next === before) return;
    try {
      await api(`/api/calendar/facilities/${fac.id}`, { method: 'PATCH', body: JSON.stringify({ [key]: next }) });
      showToast(`Updated ${fac.name} ${label}`, 'ok');
    } catch (err) {
      // A fee the server cannot read stays in its box, with the reason under it, to be corrected.
      if (errorFields(err).some((f) => f.name === key)) {
        setFeeErrors((errors) => ({ ...errors, [cell]: err.message }));
        return;
      }
      input.value = before;
      showToast(`${fac.name} ${label} was not changed: ${err.message}`, 'error');
      return;
    }
    await load();
  };

  const feeErrorProps = (fac, key) => {
    const cell = `facility-${fac.id}-${key}`;
    return feeErrors[cell] ? { 'aria-invalid': true, 'aria-describedby': `${cell}-error` } : {};
  };
  const feeError = (fac, key) => {
    const cell = `facility-${fac.id}-${key}`;
    return feeErrors[cell] ? <div id={`${cell}-error`} className="form-error" role="alert">{feeErrors[cell]}</div> : null;
  };

  return (
    <section id="section-preferences-calendar">
      <h1>{rentalsOn ? 'Calendar & Rental Settings' : 'Calendar Settings'}</h1>

      {rentalsOn && (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Reservable Facilities</h2>
        <p className="muted" style={{ marginTop: 0 }}>
          Configure which municipal spaces or facilities residents can request to reserve on the Public Portal and their daily rental fee.
        </p>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!form.name.trim() || adding) return;
            setAdding(true);
            setAddErr(null);
            try {
              await api('/api/calendar/facilities', {
                method: 'POST',
                body: JSON.stringify({ ...form, sort_order: facilities.length + 1 }),
              });
              setForm(EMPTY_FACILITY);
              showToast('Facility added', 'ok');
              await load();
            } catch (err) {
              setAddErr(err);
            } finally {
              setAdding(false);
            }
          }}
          style={{ display: 'grid', gap: '.65rem', marginBottom: '1rem' }}
        >
          <div className="row">
            <div className="field" style={{ flex: 2, minWidth: 200 }}>
              <label htmlFor="calendarprefspage-facility-name">Facility Name (required)</label>
              <input id="calendarprefspage-facility-name" required placeholder="e.g. Park Pavilion, Fire Hall" value={form.name} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, name: value })); }} />
            </div>
            <div className="field" style={{ minWidth: 110 }}>
              <label htmlFor="calendarprefspage-daily-fee">Daily Fee</label>
              <input id="calendarprefspage-daily-fee" placeholder="$75.00" value={form.daily_fee} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, daily_fee: value })); }} />
            </div>
            <div className="field" style={{ minWidth: 110 }}>
              <label htmlFor="calendarprefspage-hourly-fee-opt">Hourly Fee (opt.)</label>
              <input id="calendarprefspage-hourly-fee-opt" placeholder="$25.00" value={form.hourly_fee} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, hourly_fee: value })); }} />
            </div>
            <div className="field" style={{ minWidth: 115 }}>
              <label htmlFor="calendarprefspage-deposit-opt">Deposit (opt.)</label>
              <input id="calendarprefspage-deposit-opt" placeholder="$100.00" value={form.deposit_amount} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, deposit_amount: value })); }} />
            </div>
            <div className="field" style={{ minWidth: 120 }}>
              <label htmlFor="calendarprefspage-capacity-optional">Capacity (optional)</label>
              <input id="calendarprefspage-capacity-optional" placeholder="e.g. 60 people" value={form.capacity} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, capacity: value })); }} />
            </div>
          </div>
          <div className="row">
            <div className="field" style={{ flex: 1, minWidth: 220 }}>
              <label htmlFor="calendarprefspage-description">Description</label>
              <input id="calendarprefspage-description" placeholder="Brief description shown on Public Portal" value={form.description} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, description: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 220 }}>
              <label htmlFor="calendarprefspage-rental-rules-notes">Rental Rules / Notes</label>
              <input id="calendarprefspage-rental-rules-notes" placeholder="e.g. Key pickup at City Hall" value={form.rules} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, rules: value })); }} />
            </div>
          </div>
          <FormError error={addErr} fields={{ name: 'calendarprefspage-facility-name', daily_fee: 'calendarprefspage-daily-fee', hourly_fee: 'calendarprefspage-hourly-fee-opt', deposit_amount: 'calendarprefspage-deposit-opt', capacity: 'calendarprefspage-capacity-optional', description: 'calendarprefspage-description', rules: 'calendarprefspage-rental-rules-notes' }} />
          <div>
            <BusyButton type="submit" className="btn sm primary" busy={adding}>Add Reservable Facility</BusyButton>
          </div>
        </form>

        {loadError && (
          <div role="alert" className="error-msg">
            Facilities could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={load}>Try Again</button>
          </div>
        )}
        <div role="region" aria-label="Reservable facilities" tabIndex={0} style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Reservable facilities">
          <thead>
            <tr><th scope="col">Facility</th><th scope="col">Daily Fee</th><th scope="col">Hourly Fee</th><th scope="col">Deposit</th><th scope="col">Capacity</th><th scope="col">Status</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {facilities.map((fac) => (
              <tr key={fac.id}>
                <td>
                  <strong>{fac.name}</strong>
                  {fac.description && <div className="muted" style={{ fontSize: '.82rem' }}>{fac.description}</div>}
                </td>
                <td>
                  <input
                    aria-label={`Daily fee for ${fac.name}`}
                    {...feeErrorProps(fac, 'daily_fee')}
                    style={{ width: 90, padding: '2px 6px', fontSize: '.85rem' }}
                    defaultValue={fac.daily_fee}
                    onBlur={(e) => {
                      if (!e.target.value.trim()) e.target.value = fac.daily_fee;
                      saveFee(e.target, fac, 'daily_fee', 'daily fee');
                    }}
                  />
                  {feeError(fac, 'daily_fee')}
                </td>
                <td>
                  <input
                    aria-label={`Hourly fee for ${fac.name}`}
                    {...feeErrorProps(fac, 'hourly_fee')}
                    style={{ width: 85, padding: '2px 6px', fontSize: '.85rem' }}
                    placeholder="None"
                    defaultValue={fac.hourly_fee || ''}
                    onBlur={(e) => saveFee(e.target, fac, 'hourly_fee', 'hourly fee')}
                  />
                  {feeError(fac, 'hourly_fee')}
                </td>
                <td>
                  <input
                    aria-label={`Deposit for ${fac.name}`}
                    {...feeErrorProps(fac, 'deposit_amount')}
                    style={{ width: 85, padding: '2px 6px', fontSize: '.85rem' }}
                    placeholder="None"
                    defaultValue={fac.deposit_amount || ''}
                    onBlur={(e) => saveFee(e.target, fac, 'deposit_amount', 'deposit')}
                  />
                  {feeError(fac, 'deposit_amount')}
                </td>
                <td>{fac.capacity || '—'}</td>
                <td>
                  <span className={`badge ${fac.is_active ? 'active' : 'disabled'}`}>
                    {fac.is_active ? 'Active' : 'Hidden'}
                  </span>
                </td>
                <td>
                  <RowActions label={`More actions for facility ${fac.name}`} focusGroup="facility-remove">
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={fac.is_active ? `Hide facility ${fac.name}` : `Enable facility ${fac.name}`}
                      onClick={async () => {
                        await api(`/api/calendar/facilities/${fac.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ is_active: !fac.is_active }),
                        });
                        await load();
                        announce(`${fac.name} ${fac.is_active ? 'hidden' : 'enabled'}`);
                      }}
                    >
                      {fac.is_active ? 'Hide' : 'Enable'}
                    </button>
                      <PageLinks path={reservePath(facilitySlug(fac))} name={fac.name} />
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Delete facility ${fac.name}`}
                      data-focus-group="facility-remove"
                      onClick={async (e) => {
                        const restore = holdFocus(e.currentTarget);
                        if (!(await confirmAction(`Delete "${fac.name}" and its reservations?`))) return;
                        await api(`/api/calendar/facilities/${fac.id}`, { method: 'DELETE' });
                        await load();
                        announce(`Removed ${fac.name}`);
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
      </div>
      )}

      {events.length > 0 ? (
      <ModuleNotificationsCard
        moduleId="calendar"
        title={rentalsOn ? 'Reservation Email Notifications' : 'Program Email Notifications'}
        events={events}
      />
      ) : (
        <p className="muted">There are no calendar settings for the features that are turned on.</p>
      )}
    </section>
  );
}
