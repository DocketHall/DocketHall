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

import React, { useState } from 'react';
import LoadError from '../../core/LoadError.jsx';
import CalendarCard from './public/CalendarCard.jsx';
import FacilityReservationCard from './public/FacilityReservationCard.jsx';
import { useCalendarData } from './public/useCalendarData.js';
import { useReservationForm } from './public/useReservationForm.js';
import { useReservationLookup } from './public/useReservationLookup.js';
import BrowseRentalsCard from './public/BrowseRentalsCard.jsx';
import PaymentNotice from './public/PaymentNotice.jsx';
import { useCheckoutReturn } from '../../public/useCheckoutReturn.js';
import PaymentConfigError from '../../public/PaymentConfigError.jsx';
import ProgramsPublicSection from './ProgramsPublicSection.jsx';

/**
 * mode "all" is the calendar with everything that can be reserved; "calendar" is the calendar alone,
 * with a link to the reservation pages; "facility" is the request form for one facility (none when
 * facilityId is null, which leaves only the status lookup).
 */
export default function CalendarPublicTab({
  me = null, features = {}, mode = 'all', facilityId = null, day = '', onBrowseRentals = null,
}: {
  me?: Parameters<typeof useReservationForm>[0]['me'];
  features?: Record<string, boolean>;
  mode?: string;
  facilityId?: number | null;
  /** The day to open the calendar at, such as 2027-03-05. */
  day?: string;
  onBrowseRentals?: (() => void) | null;
}) {
  const single = mode === 'facility';
  const [busy, setBusy] = useState(false);
  const { config, paymentsEnabled, payMsg } = useCheckoutReturn(!single);
  const calendar = useCalendarData({ single, facilityId, day });
  const lookup = useReservationLookup(setBusy);
  const request = useReservationForm({ me, calendar, busy, setBusy, paymentsEnabled, setResLookupNum: lookup.setNumber });
  const { data, loadError, loadMonth } = calendar;

  return (
    <div className="stack-lg">
      <PaymentNotice payMsg={payMsg} />
      {mode !== 'calendar' && <PaymentConfigError config={config} />}
      {!single && <CalendarCard calendar={calendar} features={features} />}

      {mode === 'calendar' && onBrowseRentals && <BrowseRentalsCard onBrowseRentals={onBrowseRentals} />}

      {single && loadError && (
        <LoadError what="The request form" message={loadError} onRetry={loadMonth} />
      )}

      {features.reservations !== false && (single || (mode === 'all' && (data.facilities || []).length > 0)) && (
        <FacilityReservationCard single={single} calendar={calendar} request={request} lookup={lookup} paymentsEnabled={paymentsEnabled} busy={busy} />
      )}

      {mode === 'all' && features.programs !== false && <ProgramsPublicSection me={me} stripeEnabled={paymentsEnabled} />}
    </div>
  );
}
