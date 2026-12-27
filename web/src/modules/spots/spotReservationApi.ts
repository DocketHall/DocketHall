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

import { replaceUrl } from '../../core/router.js';
import type { SpotAnswers } from './types.js';

const STORAGE_KEY = 'dockethall_spot_order';
const BASE = '/api/calendar/spots/public';

/** What is spoken about how long the spots are held. */
export const HOLD_TOPIC = 'spot-hold';
export const ORDERS_URL = `${BASE}/orders`;
export const PERIODS_URL = BASE;
export const layoutUrl = (periodId: string, mapId: string) => `${BASE}/periods/${periodId}/maps/${mapId}`;
export const orderUrl = (number: string, step = '') => `${BASE}/orders/${encodeURIComponent(number)}${step}`;
export const isUnpaid = (order: { status: string }) => order.status === 'held' || order.status === 'awaiting_payment';
export const hasEnded = (err: { status?: number }) => err.status === 404 || err.status === 409;

/** The unpaid reservation that a link in an email or in My Account opens. */
const inAddress = () => new URLSearchParams(location.search).get('order') || '';

export const store = (value: string) => {
  if (inAddress()) replaceUrl(location.pathname);
  try {
    if (value) sessionStorage.setItem(STORAGE_KEY, value);
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch { /* private browsing: the hold simply cannot be resumed */ }
};
export const readStored = () => {
  const linked = inAddress();
  if (linked) {
    store(linked);
    return linked;
  }
  try { return sessionStorage.getItem(STORAGE_KEY) || ''; } catch { return ''; }
};

/** Answers are kept by spot. A new spot takes over those of a spot that is no longer in the order. */
export function carryAnswers(answers: Record<string, SpotAnswers>, bookings: { spot_id: number }[]) {
  const kept = new Set(bookings.map((b) => String(b.spot_id)));
  const spare = Object.entries(answers).filter(([id]) => !kept.has(id)).map(([, values]) => values);
  return Object.fromEntries(bookings.map((b) => [b.spot_id, answers[b.spot_id] || spare.shift() || {}]));
}
