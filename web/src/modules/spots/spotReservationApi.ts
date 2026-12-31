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

import { publicFetch } from '../../core/publicFetch.js';
import { replaceUrl } from '../../core/router.js';
import type { PublicSpotMapOut, PublicSpotOrderOut, ReleasedOut, SpotPeriodsOut } from '../../core/apiTypes/index.js';
import type { SpotAnswers } from './types.js';

const STORAGE_KEY = 'dockethall_spot_order';
const BASE = '/api/calendar/spots/public';

/** What is spoken about how long the spots are held. */
export const HOLD_TOPIC = 'spot-hold';

export const loadSalePeriods = () => publicFetch<SpotPeriodsOut>(BASE);
export const loadSpotLayout = (periodId: string, mapId: string) => publicFetch<PublicSpotMapOut>(`${BASE}/periods/${periodId}/maps/${mapId}`);
export const holdSpots = (body: object) => publicFetch<PublicSpotOrderOut>(`${BASE}/orders`, { body });
export const findOrder = (number: string) => publicFetch<PublicSpotOrderOut>(`${BASE}/orders/${encodeURIComponent(number)}`);
export const releaseOrder = (number: string) => publicFetch<ReleasedOut>(`${BASE}/orders/${encodeURIComponent(number)}`, { method: 'DELETE' });
export const extendHold = (number: string) => publicFetch<PublicSpotOrderOut>(`${BASE}/orders/${encodeURIComponent(number)}/extend`, { method: 'POST' });
export const chooseToPayLater = (number: string) => publicFetch<PublicSpotOrderOut>(`${BASE}/orders/${encodeURIComponent(number)}/pay-later`, { method: 'POST' });
export const sendOrderDetails = (number: string, body: FormData) => (
  publicFetch<PublicSpotOrderOut>(`${BASE}/orders/${encodeURIComponent(number)}/details`, { body, fallback: 'Your application could not be saved' })
);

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
