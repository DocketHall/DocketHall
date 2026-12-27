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
import BusyButton from '../../../core/BusyButton.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import { shownFee } from '../../../core/money.js';
import type { PublicRegistration } from '../types.js';

/** What the person is told about a place they registered for or confirmed. */
export interface PlaceNotice {
  registration: PublicRegistration;
  /** What follows the number. */
  text: string;
  note: string;
}

/** The result of registering or confirming, with the fee button when one can be paid. */
export default function RegistrationMessage({ place: { registration, text, note }, showPay, paying, startPayment }: {
  place: PlaceNotice;
  showPay: boolean | number | null | undefined;
  paying: boolean;
  startPayment: (registration: PublicRegistration) => void;
}) {
  return (
    <SentConfirmation heading={<><span className="reference">{registration.registration_number}</span>: {text}</>}>
      {note && <p>{note}</p>}
      {showPay && (
        <BusyButton className="btn sm primary" busy={paying} onClick={() => startPayment(registration)}>
          {paying ? 'Redirecting…' : `Pay Registration Fee (${shownFee(registration.fee_amount)})`}
        </BusyButton>
      )}
    </SentConfirmation>
  );
}
