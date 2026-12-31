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
import { feeText } from '../../../core/money.js';
import BusyButton from '../../../core/BusyButton.jsx';
import StatusLookup from '../../../core/StatusLookup.jsx';
import LookupFee from './LookupFee.jsx';
import { holdText } from './programRegistrationText.js';
import type { StatusLookupState } from '../../../core/useStatusLookup.js';
import type { RegistrationLookupOut } from '../../../core/apiTypes/index.js';

export default function ProgramStatusLookup({ lookup, canPay, paying, startPayment }: {
  lookup: StatusLookupState<RegistrationLookupOut>;
  canPay: (registration: RegistrationLookupOut) => boolean;
  paying: boolean;
  startPayment: (registration: RegistrationLookupOut) => void;
}) {
  return (
    <div className="divided column-narrow">
      <StatusLookup
        lookup={lookup}
        heading={<h3 className="panel-title">Check Program Registration Status</h3>}
        label="Registration number"
        hint="For example: REG-2026-0001-1A2B3C4D."
        kind="registration_status"
        about={(found) => found.program_title}
      >
        {(found) => (
          <>
            <LookupFee of={found} />
            {found.program_cancelled && <p>The city cancelled this program. If you paid a fee, contact City Hall about a refund.</p>}
            {found.hold_expires_at && <p className="help-text">{holdText(found)}</p>}
            {canPay(found) && (
              <BusyButton className="btn sm primary" busy={paying} onClick={() => startPayment(found)}>
                {paying ? 'Redirecting…' : `Pay Registration Fee Online (${feeText(found.fee_amount)})`}
              </BusyButton>
            )}
          </>
        )}
      </StatusLookup>
    </div>
  );
}
