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

import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PropertyProfile } from '../detailTypes.js';
import type { PropertyProfileOut } from '../../../core/apiTypes/index.js';

/** Fetch the profile of whichever parcel was asked for last. */
export function useProfileLoader(setProfile: Dispatch<SetStateAction<PropertyProfile | null>>) {
  const [profileQuery, setProfileQuery] = useState<{ pid: string; addr: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [profileError, setProfileError] = useState('');

  const loadProfile = useCallback((pid: string, addr: string) => {
    const named = pid.trim() || addr.trim();
    setProfileQuery(named ? { pid: pid.trim(), addr: addr.trim() } : null);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(Boolean(profileQuery));
    setProfileError('');
    if (!profileQuery) return undefined;
    const params = new URLSearchParams();
    if (profileQuery.pid) params.set('parcel_id', profileQuery.pid);
    if (profileQuery.addr) params.set('address', profileQuery.addr);
    api<PropertyProfileOut>(`/api/permits/parcels/profile?${params.toString()}`)
      .then((res) => { if (active) setProfile(res); })
      .catch((err) => { if (active) setProfileError(err.message || 'the city did not answer'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [profileQuery, setProfile]);

  // A new object asks again.
  return { loading, loadProfile, profileError, retryProfile: () => setProfileQuery((q) => q && { ...q }) };
}
