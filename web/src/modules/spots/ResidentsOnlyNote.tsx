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
import { isResident } from '../../core/savedAddresses.js';
import type { SavedAddress } from '../../core/savedAddresses.js';
import { counted } from '../../core/words.js';

type Me = { addresses?: SavedAddress[] } | null | undefined;

const ACCOUNT = '/app/my-account';

function nextStep(me: Me) {
  if (!me) return <><a href={`/?next=${encodeURIComponent(ACCOUNT)}`}>Sign in or create an account</a> to reserve one. If the city has not verified your address yet, ask for that under My Account.</>;
  if ((me.addresses || []).some((a) => a.verification?.waiting)) return 'The city is checking your address. You can reserve a spot once it is verified.';
  return <>Ask the city to verify your address under <a href={ACCOUNT}>My Account</a>, then come back.</>;
}

/** Who may buy in a sale for residents, and what somebody who may not can do about it. */
export default function ResidentsOnlyNote({ me, limit }: { me?: Me; limit: number }) {
  return (
    <>
      <p>
        <strong>These spots are for residents only.</strong>{' '}
        {isResident(me) ? 'The city has verified your address.' : nextStep(me)}
      </p>
      {limit > 0 && <p>Each household can have {counted(limit, 'spot')}, counting everyone at the same address.</p>}
    </>
  );
}
