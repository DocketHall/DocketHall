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
import type { Verification } from '../savedAddresses.js';
import { formatDateOnly } from '../api.js';

const SAYS: Partial<Record<Verification['state'], (v: Verification) => string>> = {
  verified: (v) => `Verified until ${formatDateOnly(v.until)}.${v.is_resident ? '' : ' The city does not count it for services that are for residents only.'}`,
  declined: (v) => `The city could not verify this address: ${v.reason}`,
  ended: (v) => `The city no longer counts this address as verified: ${v.reason}`,
  expired: (v) => `Verification ended on ${formatDateOnly(v.until)}.`,
};

/** Where an address stands with the city. Nothing when nobody asked. */
export default function AddressStanding({ verification }: { verification?: Verification | null }) {
  if (!verification) return null;
  // What was refused before is no answer to the request that is waiting now.
  const answered = verification.waiting && (verification.state === 'declined' || verification.state === 'ended');
  const said = answered ? undefined : SAYS[verification.state]?.(verification);
  return (
    <>
      {said && <div>{said}</div>}
      {verification.waiting && <div>The city is checking this address. You will get an email when it is done.</div>}
    </>
  );
}
