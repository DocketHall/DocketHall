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
import { api } from '../api.js';
import { saveKnownContact } from '../contactPrefill.js';
import { formPayload } from '../formFields.js';
import { useLoad } from '../useLoad.js';
import type { FieldValues } from '../formFields.js';
import type { SavedAddress } from '../types.js';
import type { AccountSummary } from './types.js';

const NO_PROFILE = { first_name: '', last_name: '', email: '', phone: '', preferred_contact: '' };

/** The account's activity, and the profile fields it fills in. */
export function useAccountSummary() {
  const [data, setData] = useState<AccountSummary | null>(null);
  const [profile, setProfile] = useState<FieldValues>(NO_PROFILE);

  const fetchSummary = useCallback(async () => {
    const res = await api<AccountSummary>('/api/my-account/summary');
    setData(res);
    setProfile(formPayload(NO_PROFILE, res?.user));
    const full = [res?.user?.first_name, res?.user?.last_name].filter(Boolean).join(' ');
    saveKnownContact({ name: full, email: res?.user?.email || '', phone: res?.user?.phone || '' });
  }, []);
  const { loading, loadError, reload: load } = useLoad(fetchSummary, 'Failed to load account summary');

  useEffect(() => {
    window.addEventListener('dockethall:payment-verified', load);
    return () => window.removeEventListener('dockethall:payment-verified', load);
  }, [load]);

  // Without loading the page again, which would undo an unsaved change to the profile.
  const setAddresses = useCallback((addresses: SavedAddress[]) => {
    // Addresses can only be changed on a page that has loaded.
    setData((d) => ({ ...d!, user: { ...d!.user, addresses } }));
    window.dispatchEvent(new CustomEvent('dockethall:me-updated', { detail: { addresses } }));
  }, []);

  return { data, loading, loadError, load, profile, setProfile, setAddresses };
}
