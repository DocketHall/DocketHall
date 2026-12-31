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

import { useCallback, useState } from 'react';
import { useApi } from '../../../core/useApi.js';
import type { PropertyProfileOut } from '../../../core/apiTypes/index.js';

/** The profile of whichever parcel was asked for last. The one before it stays until the next is here, also when that fails. */
export function useProfileLoader() {
  const [asked, setAsked] = useState<string | null>(null);
  const { data, error, asking, reload } = useApi<PropertyProfileOut>(
    asked && `/api/permits/parcels/profile?${asked}`, { keep: true, fallback: 'the city did not answer' },
  );

  const loadProfile = useCallback((pid: string, addr: string) => {
    const named = new URLSearchParams({ ...(pid.trim() && { parcel_id: pid.trim() }), ...(addr.trim() && { address: addr.trim() }) });
    setAsked(named.toString() || null);
  }, []);

  return { profile: (asked && data) || null, loading: asking, loadProfile, profileError: error, retryProfile: reload };
}
