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
import type { UnpaidItem } from './types.js';
import { api } from '../api.js';
import { refresh } from '../loaded.js';
import { safeHttpUrl } from '../safeUrl.js';
import { useToast } from '../toast.jsx';
import type { CheckoutOut, VerificationSentOut } from '../apiTypes/index.js';

/** Paying online and asking for a verification email. */
export function useAccountActions() {
  const showToast = useToast();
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

  return { sendingVerify, payingKey, handlePayOnline, handleRequestVerification };
}
