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

import { useCallback, useEffect, useMemo, useState, type SetStateAction } from 'react';
import { saveKnownContact } from '../contactPrefill.js';
import { formPayload } from '../formFields.js';
import { useApi } from '../useApi.js';
import type { SavedAddress } from '../types.js';
import type { AccountSummaryOut } from '../apiTypes/index.js';

export const NO_PROFILE = { first_name: '', last_name: '', email: '', phone: '' };

/** The account's activity, and the profile form: what is on file until somebody types in it. */
export function useAccountSummary() {
  const { data, loading, asking, error, reload, change } = useApi<AccountSummaryOut>('/api/my-account/summary', { fallback: 'Failed to load account summary' });
  const user = data?.user;
  const onFile = useMemo(() => formPayload(NO_PROFILE, user), [user]);
  const [typed, setTyped] = useState<typeof NO_PROFILE | null>(null);
  const setProfile = useCallback((next: SetStateAction<typeof NO_PROFILE>) => {
    setTyped((now) => (typeof next === 'function' ? next(now ?? onFile) : next));
  }, [onFile]);

  useEffect(() => {
    if (!user) return;
    const full = [user.first_name, user.last_name].filter(Boolean).join(' ');
    saveKnownContact({ name: full, email: user.email || '', phone: user.phone || '' });
  }, [user]);

  const setAddresses = useCallback((addresses: SavedAddress[]) => {
    change((now) => ({ ...now, user: { ...now.user, addresses } }));
    window.dispatchEvent(new CustomEvent('dockethall:me-updated', { detail: { addresses } }));
  }, [change]);

  return {
    data, loading, asking, loadError: error, reload, profile: typed ?? onFile, setProfile, profileSaved: () => setTyped(null), setAddresses,
  };
}
