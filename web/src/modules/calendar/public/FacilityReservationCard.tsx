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

import { useState } from 'react';
import FacilityAvailability from './FacilityAvailability.jsx';
import FacilityComparison from './FacilityComparison.jsx';
import ReservationForm from './ReservationForm.jsx';
import ReservationStatus from './ReservationStatus.jsx';
import { useReservationLookup } from './useReservationLookup.js';
import type { Me } from './useReservationForm.js';
import type { BookedSlot, Facility } from '../types.js';

/** Asking for a facility, and looking up a request. `single`: on the page of one facility, or of none. */
export default function FacilityReservationCard({
  me, single, facilities, slots, failed, month, onMonth, date, onDate, paymentsEnabled,
}: {
  me?: Me;
  single: boolean;
  facilities: Facility[];
  slots: BookedSlot[];
  /** The times that are taken could not be loaded. */
  failed: boolean;
  month: string;
  onMonth: (month: string) => void;
  date: string;
  onDate: (iso: string) => void;
  paymentsEnabled: boolean;
}) {
  const [picked, setPicked] = useState('');
  const facility = facilities.find((f) => String(f.id) === picked) ?? facilities[0] ?? null;
  const { lookup, paying, payFee } = useReservationLookup();

  return (
    <div className="card">
      {facility && (
        <>
          <h2>{single ? 'Request this facility' : 'Reserve a City Facility'}</h2>
          {!single && (
            <>
              <FacilityComparison facilities={facilities} facId={String(facility.id)} onSelect={setPicked} />
              <p className="muted">
                Click a date on the calendar above or choose a date below to request a reservation.
              </p>
            </>
          )}
          <ReservationForm
            me={me}
            facilities={facilities}
            facility={facility}
            onFacility={setPicked}
            date={date}
            onDate={onDate}
            slots={slots}
            single={single}
            availability={single && !failed && (
              <FacilityAvailability facility={facility} month={month} onMonth={onMonth} slots={slots} date={date} onDate={onDate} />
            )}
            paymentsEnabled={paymentsEnabled}
            onSent={lookup.setNumber}
          />
        </>
      )}

      <ReservationStatus lookup={lookup} paymentsEnabled={paymentsEnabled} paying={paying} payFee={payFee} />
    </div>
  );
}
