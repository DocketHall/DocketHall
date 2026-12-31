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
import type { FormEvent } from 'react';
import type { AccountData, UnpaidItem } from './types.js';
import type { NO_PROFILE } from './useAccountSummary.js';
import { api } from '../api.js';
import { refresh } from '../loaded.js';
import { saveKnownContact } from '../contactPrefill.js';
import { changedFields, formPayload } from '../formFields.js';
import { safeHttpUrl } from '../safeUrl.js';
import { useToast } from '../toast.jsx';
import type { CheckoutOut, VerificationSentOut } from '../apiTypes/index.js';

/** Paying online, saving the profile and asking for a verification email. */
export function useAccountActions({ data, profile, profileSaved }: {
  data: AccountData | null | undefined; profile: typeof NO_PROFILE; profileSaved: () => void;
}) {
  const showToast = useToast();
  const [savingProfile, setSavingProfile] = useState(false);
  const [sendingVerify, setSendingVerify] = useState(false);
  const [payingKey, setPayingKey] = useState('');

  const handlePayOnline = async (item: UnpaidItem) => {
    setPayingKey(item.key);
    try {
      const res = await api<CheckoutOut>('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: item.item_type, item_id: item.item_id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) {
        window.location.assign(safeUrl);
      } else {
        showToast('Unable to start online checkout', 'error');
      }
    } catch (err) {
      showToast((err as Error).message || 'Payment checkout failed', 'error');
    } finally {
      setPayingKey('');
    }
  };

  const [profileError, setProfileError] = useState<unknown>(null);
  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setProfileError(null);
    setSavingProfile(true);
    try {
      const clean = formPayload(profile, profile);
      const changes = changedFields(clean, formPayload(profile, data?.user));
      if (!Object.keys(changes).length) {
        showToast('No changes to save', 'ok');
        return;
      }
      await api('/api/my-account/profile', {
        method: 'PUT',
        body: JSON.stringify(changes),
      });
      saveKnownContact({
        name: [clean.first_name, clean.last_name].filter(Boolean).join(' '),
        email: clean.email,
        phone: clean.phone,
      });
      window.dispatchEvent(new CustomEvent('dockethall:me-updated', { detail: clean }));
      showToast('Profile updated', 'ok');
      await refresh('/api/my-account');
      profileSaved();
    } catch (err) {
      setProfileError(err);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleRequestVerification = async () => {
    setSendingVerify(true);
    try {
      const res = await api<VerificationSentOut>('/api/my-account/verify-email/request', { method: 'POST' });
      showToast(res?.message || 'Verification email sent', 'ok');
      if (res?.already_verified) {
        await refresh('/api/my-account');
      }
    } catch (err) {
      showToast((err as Error).message || 'Failed to send verification email', 'error');
    } finally {
      setSendingVerify(false);
    }
  };

  return {
    savingProfile, sendingVerify, payingKey, profileError, handlePayOnline, handleSaveProfile,
    handleRequestVerification,
  };
}
