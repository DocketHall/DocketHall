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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useLoad } from '../../core/useLoad.js';
import FacilityAddForm from './prefs/FacilityAddForm.jsx';
import FacilityTable from './prefs/FacilityTable.jsx';
import useFacilityFees from './prefs/useFacilityFees.jsx';
import type { ComponentType, FormEvent } from 'react';
import type { Facility } from './types.js';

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

// TypeScript reads the card's `events = []` default as a list that holds nothing, so say what it takes.
const NotificationsCard = ModuleNotificationsCard as ComponentType<{
  moduleId: string; title: string; events: typeof CALENDAR_NOTIFICATION_EVENTS;
}>;

const EMPTY_FACILITY = { name: '', daily_fee: '$75.00', hourly_fee: '', deposit_amount: '', capacity: '', description: '', rules: '' };

export default function CalendarPrefsPage() {
  const showToast = useToast();
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const events = CALENDAR_NOTIFICATION_EVENTS.filter(
    (e) => (e.key === 'calendar_reservation_requested' ? rentalsOn : programsOn),
  );
  const [facilities, setFacilities] = useState<Facility[]>([]);
  const [form, setForm] = useState(EMPTY_FACILITY);

  const [adding, setAdding] = useState(false);
  const [addErr, setAddErr] = useState<unknown>(null);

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

  const { saveFee, feeErrorProps, feeError } = useFacilityFees(load);

  const addFacility = async (e: FormEvent) => {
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
  };

  return (
    <section id="section-preferences-calendar">
      <h1>{rentalsOn ? 'Calendar & Rental Settings' : 'Calendar Settings'}</h1>

      {rentalsOn && (
      <div className="card">
        <h2>Reservable Facilities</h2>
        <p className="muted">
          Configure which municipal spaces or facilities residents can request to reserve on the Public Portal and their daily rental fee.
        </p>

        <FacilityAddForm form={form} setForm={setForm} adding={adding} addErr={addErr} onSubmit={addFacility} />

        {loadError && (
          <div role="alert" className="error-msg">
            Facilities could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={load}>Try Again</button>
          </div>
        )}
        <FacilityTable facilities={facilities} feeErrorProps={feeErrorProps} feeError={feeError} saveFee={saveFee} load={load} />
      </div>
      )}

      {events.length > 0 ? (
      <NotificationsCard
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
