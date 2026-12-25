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

// The second detail that opened a bill, kept in this tab while the payer is at the payment page, so the bill
// can be shown again on return. It never goes in the address. session.js clears it at sign-out.
const PAY_RETURN_KEY = 'dockethall_pay_return';
const KEEP_MS = 30 * 60 * 1000;

const same = (a: unknown, b: unknown) => String(a || '').toUpperCase() === String(b || '').toUpperCase();

/** Call just before leaving for the payment page. */
export function keepProofForReturn(reference: string, proof: string) {
  try {
    sessionStorage.removeItem(PAY_RETURN_KEY);
    if (reference && proof) sessionStorage.setItem(PAY_RETURN_KEY, JSON.stringify({ reference, proof, at: Date.now() }));
  } catch { /* without storage the payer types it again */ }
}

/** The detail kept for this bill, or ''. It is given out once. */
export function takeProofForReturn(reference: string) {
  try {
    const kept = JSON.parse(sessionStorage.getItem(PAY_RETURN_KEY) || 'null');
    sessionStorage.removeItem(PAY_RETURN_KEY);
    const fresh = kept && Date.now() - kept.at < KEEP_MS;
    return fresh && same(kept.reference, reference) ? String(kept.proof || '') : '';
  } catch {
    return '';
  }
}
