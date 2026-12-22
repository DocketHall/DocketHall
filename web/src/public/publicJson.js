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
import { ApiError, formatApiError } from '../core/api.js';
import { safeHttpUrl } from '../core/safeUrl.js';

/**
 * Fetch JSON for public pages. Unlike `api()`, a 401 does not redirect the visitor.
 * @param {string} url
 * @param {RequestInit} [opts]
 * @param {string} [fallback] Message when the server gives no reason
 * @returns {Promise<any>}
 */
export async function publicJson(url, opts = {}, fallback = 'The city website could not be reached') {
  const init = opts.body
    ? { ...opts, headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch', ...(opts.headers || {}) } }
    : opts;
  const res = await fetch(url, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(formatApiError(data, fallback), res.status, data?.detail);
  return data;
}

/**
 * Start an online payment and send the visitor to the checkout page.
 * @param {'reservation' | 'program_registration' | 'spot_order'} itemType
 * @param {number} itemId
 * @param {string} referenceNumber
 */
export async function startCheckout(itemType, itemId, referenceNumber) {
  const data = await publicJson('/api/payments/checkout', {
    method: 'POST',
    body: JSON.stringify({ item_type: itemType, item_id: itemId, reference_number: referenceNumber || '' }),
  }, 'Could not start checkout');
  const safeUrl = safeHttpUrl(data?.checkout_url);
  if (!safeUrl) throw new Error('Could not start checkout');
  window.location.href = safeUrl;
}

/** True when a fee text such as "$25.00" asks for a payment. */
export function hasFee(amount) {
  return /[1-9]/.test(String(amount || ''));
}
