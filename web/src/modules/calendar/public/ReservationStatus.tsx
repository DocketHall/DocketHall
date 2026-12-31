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
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import StatusLookup from '../../../core/StatusLookup.jsx';
import { feeWithTotal, hasPayableFee } from '../../../core/money.js';
import LookupFee from './LookupFee.jsx';
import type { StatusLookupState } from '../../../core/useStatusLookup.js';
import type { ReservationLookupOut } from '../../../core/apiTypes/index.js';

export default function ReservationStatus({ lookup, paymentsEnabled, paying, payFee }: {
  lookup: StatusLookupState<ReservationLookupOut>;
  paymentsEnabled: boolean;
  paying: boolean;
  payFee: (found: ReservationLookupOut) => void;
}) {
  return (
    <div className="divided column-narrow">
      <StatusLookup
        lookup={lookup}
        heading={<h3 className="panel-title">Check Existing Reservation Status</h3>}
        label="Reservation number"
        hint="For example: RES-2026-0001-1A2B3C4D."
        kind="reservation_status"
        about={(found) => `${found.facility_name} on ${formatDateOnly(found.event_date)}`}
      >
        {(found) => (
          <>
            <LookupFee of={found} />
            {paymentsEnabled && found.id && found.status === 'approved'
              && found.payment_status === 'unpaid' && hasPayableFee(found.fee_amount) && (
              <BusyButton className="btn sm primary" busy={paying} onClick={() => payFee(found)}>
                {paying ? 'Please wait…' : `Pay Rental Fee Online (${feeWithTotal(found.fee_amount)})`}
              </BusyButton>
            )}
          </>
        )}
      </StatusLookup>
    </div>
  );
}
