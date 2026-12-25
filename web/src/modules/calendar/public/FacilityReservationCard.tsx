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
import FacilityComparison from './FacilityComparison.jsx';
import ReservationForm from './ReservationForm.jsx';
import ReservationStatus from './ReservationStatus.jsx';
import type { useCalendarData } from './useCalendarData.js';
import type { useReservationForm } from './useReservationForm.js';
import type { useReservationLookup } from './useReservationLookup.js';

export default function FacilityReservationCard({ single, calendar, request, lookup, paymentsEnabled, busy }: {
  single: boolean;
  calendar: ReturnType<typeof useCalendarData>;
  request: ReturnType<typeof useReservationForm>;
  lookup: ReturnType<typeof useReservationLookup>;
  paymentsEnabled: boolean;
  busy: boolean;
}) {
  const { data, facId, setFacId } = calendar;
  const { selectedFac } = request;

  return (
    <div className="card">
      {single && !selectedFac ? null : (
      <>
      <h2>{single ? 'Request this facility' : 'Reserve a City Facility'}</h2>
      {!single && (
      <>
      <FacilityComparison facilities={data.facilities} facId={facId} onSelect={setFacId} />
      <p className="muted">
        Click a date on the calendar above or choose a date below to request a reservation.
      </p>
      </>
      )}
      <ReservationForm calendar={calendar} request={request} single={single} busy={busy} />
      </>
      )}

      <ReservationStatus lookup={lookup} paymentsEnabled={paymentsEnabled} busy={busy} />
    </div>
  );
}
