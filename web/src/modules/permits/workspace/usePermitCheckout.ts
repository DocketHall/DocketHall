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
import { api } from '../../../core/api.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import type { ShowToast } from '../detailTypes.js';
import type { CheckoutOut } from '../../../core/apiTypes/index.js';

/** Goes to the page where the permit's balance is paid. */
export function usePermitCheckout(permitId: number, showToast: ShowToast) {
  const [busy, setBusy] = useState(false);
  const startPermitCheckout = async () => {
    setBusy(true);
    try {
      const res = await api<CheckoutOut>('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: 'permit', item_id: permitId }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) window.location.href = safeUrl;
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return { busy, startPermitCheckout };
}
