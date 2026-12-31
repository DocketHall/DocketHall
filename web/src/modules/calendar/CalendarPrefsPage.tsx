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
import LoadError from '../../core/LoadError.jsx';
import { useFeature } from '../../core/features.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { listOf } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import FacilityAddForm from './prefs/FacilityAddForm.jsx';
import FacilityTable from './prefs/FacilityTable.jsx';
import useFacilityFees from './prefs/useFacilityFees.jsx';
import type { ReservationFacilityOut } from '../../core/apiTypes/index.js';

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

export default function CalendarPrefsPage() {
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const events = CALENDAR_NOTIFICATION_EVENTS.filter(
    (e) => (e.key === 'calendar_reservation_requested' ? rentalsOn : programsOn),
  );
  const { data, error: loadError, reload } = useApi<ReservationFacilityOut[]>(rentalsOn ? '/api/calendar/facilities' : null, { fallback: 'Facilities could not be loaded' });
  const facilities = listOf(data);
  const { saveFee, feeErrorProps, feeError } = useFacilityFees();

  return (
    <section id="section-preferences-calendar">
      <h1>{rentalsOn ? 'Calendar & Rental Settings' : 'Calendar Settings'}</h1>

      {rentalsOn && (
      <div className="card">
        <h2>Reservable Facilities</h2>
        <p className="muted">
          Configure which municipal spaces or facilities residents can request to reserve on the Public Portal and their daily rental fee.
        </p>

        <FacilityAddForm count={facilities.length} />

        {loadError && (
          <LoadError what="Facilities" message={loadError} onRetry={reload} />
        )}
        <FacilityTable facilities={facilities} feeErrorProps={feeErrorProps} feeError={feeError} saveFee={saveFee} />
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
