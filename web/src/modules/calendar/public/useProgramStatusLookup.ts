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
import { publicJson } from '../../../public/publicJson.js';
import type { FormEvent } from 'react';
import type { PublicRegistration } from '../types.js';

/** Looking a registration up by its number. */
export default function useProgramStatusLookup() {
  const [lookupNum, setLookupNum] = useState('');
  const [lookupRes, setLookupRes] = useState<PublicRegistration | null>(null);
  const [lookupErr, setLookupErr] = useState('');
  const [lookupBusy, setLookupBusy] = useState(false);

  const checkStatus = async (e: FormEvent) => {
    e.preventDefault();
    setLookupErr('');
    setLookupRes(null);
    setLookupBusy(true);
    try {
      setLookupRes(await publicJson(
        `/api/calendar/programs/registrations/public-lookup?registration_number=${encodeURIComponent(lookupNum.trim())}`,
        {},
        'Registration not found',
      ));
    } catch (ex) {
      setLookupErr((ex as Error).message);
    } finally {
      setLookupBusy(false);
    }
  };

  return { lookupNum, setLookupNum, lookupRes, lookupErr, lookupBusy, checkStatus };
}
