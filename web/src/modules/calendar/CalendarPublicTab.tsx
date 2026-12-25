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
import CalendarCard from './public/CalendarCard.jsx';
import FacilityReservationCard from './public/FacilityReservationCard.jsx';
import { useCalendarData } from './public/useCalendarData.js';
import { useReservationForm } from './public/useReservationForm.js';
import { useReservationLookup } from './public/useReservationLookup.js';
import BrowseRentalsCard from './public/BrowseRentalsCard.jsx';
import PaymentNotice from './public/PaymentNotice.jsx';
import { useCheckoutReturn } from '../../public/useCheckoutReturn.js';
import ProgramsPublicSection from './ProgramsPublicSection.jsx';

/**
 * mode "all" is the calendar with everything that can be reserved; "calendar" is the calendar alone,
 * with a link to the reservation pages; "facility" is the request form for one facility (none when
 * facilityId is null, which leaves only the status lookup).
 */
export default function CalendarPublicTab({
  me = null, features = {}, mode = 'all', facilityId = null, onBrowseRentals = null,
}: {
  me?: Parameters<typeof useReservationForm>[0]['me'];
  features?: Record<string, boolean>;
  mode?: string;
  facilityId?: number | null;
  onBrowseRentals?: (() => void) | null;
}) {
  const single = mode === 'facility';
  const [busy, setBusy] = useState(false);
  const { paymentsEnabled, payMsg } = useCheckoutReturn(!single);
  const calendar = useCalendarData({ single, facilityId });
  const lookup = useReservationLookup(setBusy);
  const request = useReservationForm({ me, calendar, busy, setBusy, paymentsEnabled, setResLookupNum: lookup.setResLookupNum });
  const { data, loadError, loadMonth } = calendar;

  return (
    <div className="stack-lg">
      <PaymentNotice payMsg={payMsg} />
      {!single && <CalendarCard calendar={calendar} features={features} />}

      {mode === 'calendar' && onBrowseRentals && <BrowseRentalsCard onBrowseRentals={onBrowseRentals} />}

      {single && loadError && (
        <div role="alert" className="error-msg">
          The request form could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadMonth}>Try Again</button>
        </div>
      )}

      {features.reservations !== false && (single || (mode === 'all' && (data.facilities || []).length > 0)) && (
        <FacilityReservationCard single={single} calendar={calendar} request={request} lookup={lookup} paymentsEnabled={paymentsEnabled} busy={busy} />
      )}

      {mode === 'all' && features.programs !== false && <ProgramsPublicSection me={me} stripeEnabled={paymentsEnabled} />}
    </div>
  );
}
