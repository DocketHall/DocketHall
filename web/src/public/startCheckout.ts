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

import { safeHttpUrl } from '../core/safeUrl.js';
import { publicFetch } from '../core/publicFetch.js';
import type { CheckoutOut } from '../core/apiTypes/index.js';

/** Open the payment page for one thing that is owed. */
export async function startCheckout(itemType: string, itemId: number, referenceNumber?: string) {
  const data = await publicFetch<CheckoutOut>('/api/payments/checkout', {
    body: { item_type: itemType, item_id: itemId, reference_number: referenceNumber || '' },
    fallback: 'Could not start checkout',
  });
  const safeUrl = safeHttpUrl(data?.checkout_url);
  if (!safeUrl) throw new Error('Could not start checkout');
  window.location.href = safeUrl;
}
