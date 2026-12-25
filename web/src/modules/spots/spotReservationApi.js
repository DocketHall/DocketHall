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

const STORAGE_KEY = 'dockethall_spot_order';
const BASE = '/api/calendar/spots/public';

export const ORDERS_URL = `${BASE}/orders`;
export const PERIODS_URL = BASE;
export const layoutUrl = (periodId, mapId) => `${BASE}/periods/${periodId}/maps/${mapId}`;
export const orderUrl = (number, step = '') => `${BASE}/orders/${encodeURIComponent(number)}${step}`;
export const post = { method: 'POST', headers: { 'X-Requested-With': 'fetch' } };
export const isUnpaid = (order) => order.status === 'held' || order.status === 'awaiting_payment';
export const hasEnded = (err) => err.status === 404 || err.status === 409;

export const readStored = () => {
  try { return sessionStorage.getItem(STORAGE_KEY) || ''; } catch { return ''; }
};
export const store = (value) => {
  try {
    if (value) sessionStorage.setItem(STORAGE_KEY, value);
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch { /* private browsing: the hold simply cannot be resumed */ }
};

/** Answers are kept by spot. A new spot takes over those of a spot that is no longer in the order. */
export function carryAnswers(answers, bookings) {
  const kept = new Set(bookings.map((b) => String(b.spot_id)));
  const spare = Object.entries(answers).filter(([id]) => !kept.has(id)).map(([, values]) => values);
  return Object.fromEntries(bookings.map((b) => [b.spot_id, answers[b.spot_id] || spare.shift() || {}]));
}
