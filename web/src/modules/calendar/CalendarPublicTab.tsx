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
import CalendarCard from './public/CalendarCard.jsx';
import FacilityReservationCard from './public/FacilityReservationCard.jsx';
import { isDay } from './public/months.js';
import { usePickedDay } from './public/usePickedDay.js';
import { usePublicCalendar } from './public/usePublicCalendar.js';
import BrowseRentalsCard from './public/BrowseRentalsCard.jsx';
import PaymentNotice from './public/PaymentNotice.jsx';
import { useCheckoutReturn } from '../../public/useCheckoutReturn.js';
import PaymentConfigError from '../../public/PaymentConfigError.jsx';
import ProgramsPublicSection from './ProgramsPublicSection.jsx';
import type { Me } from './public/useReservationForm.js';

/**
 * mode "all" is the calendar with everything that can be reserved; "calendar" is the calendar alone,
 * with a link to the reservation pages; "facility" is the request form for one facility (none when
 * facilityId is null, which leaves only the status lookup).
 */
export default function CalendarPublicTab({
  me = null, features = {}, mode = 'all', facilityId = null, day = '', onBrowseRentals = null,
}: {
  me?: Me;
  features?: Record<string, boolean>;
  mode?: string;
  facilityId?: number | null;
  /** The day to open the calendar at, such as 2027-03-05. */
  day?: string;
  onBrowseRentals?: (() => void) | null;
}) {
  const single = mode === 'facility';
  const { config, paymentsEnabled, payMsg } = useCheckoutReturn(!single);
  const { month, setMonth, date, pick } = usePickedDay(day);
  const { items, slots, boards, facilities, loading, error, reload } = usePublicCalendar(month, { single, onlyFacility: facilityId });

  return (
    <div className="stack-lg">
      <PaymentNotice payMsg={payMsg} />
      {mode !== 'calendar' && <PaymentConfigError config={config} />}
      {!single && (
        <CalendarCard
          month={month}
          onMonth={setMonth}
          date={date}
          onDate={pick}
          items={items}
          loading={loading}
          error={error}
          onRetry={reload}
          noSuchDay={Boolean(day) && !isDay(day)}
          showReservations={features.reservations !== false}
          boards={boards}
        />
      )}

      {mode === 'calendar' && onBrowseRentals && <BrowseRentalsCard onBrowseRentals={onBrowseRentals} />}

      {single && error && (
        <LoadError what="The request form" message={error} onRetry={reload} />
      )}

      {features.reservations !== false && (single || (mode === 'all' && facilities.length > 0)) && (
        <FacilityReservationCard
          me={me}
          single={single}
          facilities={facilities}
          slots={slots}
          failed={Boolean(error)}
          month={month}
          onMonth={setMonth}
          date={date}
          onDate={pick}
          paymentsEnabled={paymentsEnabled}
        />
      )}

      {mode === 'all' && features.programs !== false && <ProgramsPublicSection me={me} stripeEnabled={paymentsEnabled} />}
    </div>
  );
}
