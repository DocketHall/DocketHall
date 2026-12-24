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

import { mailingAddressText } from './savedAddresses.js';

// Kept only in this page's memory, and only for a while, so the next person at a shared
// computer does not find them.
const KEEP_MS = 10 * 60 * 1000;
let known = {};
let usedAt = 0;

/** Forget the contact details typed so far. */
export function forgetKnownContact() {
  known = {};
}

/**
 * Load the contact details typed into earlier forms on this page and merge with authenticated
 * user metadata (WCAG 2.2 SC 3.3.7 Redundant Entry).
 * @param {{ email?: string, first_name?: string, last_name?: string, phone?: string,
 *   addresses?: import('./savedAddresses.js').SavedAddress[] } | null} [me]
 * @returns {{ name: string, email: string, phone: string, address: string, organization: string }}
 */
export function loadKnownContact(me = null) {
  if (Date.now() - usedAt > KEEP_MS) forgetKnownContact();
  usedAt = Date.now();
  const stored = known;

  const str = (v) => (typeof v === 'string' ? v.trim() : '');
  const fullName = [str(me?.first_name), str(me?.last_name)].filter(Boolean).join(' ');
  return {
    name: fullName || str(stored.name),
    email: str(me?.email) || str(stored.email),
    phone: str(me?.phone) || str(stored.phone),
    address: mailingAddressText(me) || str(stored.address),
    organization: str(stored.organization),
  };
}

/**
 * Remember non-empty contact fields so the next form on this page starts with them.
 * @param {{ name?: string, email?: string, phone?: string, address?: string, organization?: string }} partial
 */
export function saveKnownContact(partial = {}) {
  if (!partial || typeof partial !== 'object') return;
  const next = { ...loadKnownContact() };
  for (const key of ['name', 'email', 'phone', 'address', 'organization']) {
    const val = typeof partial[key] === 'string' ? partial[key].trim() : '';
    if (val) next[key] = val;
  }
  known = next;
}
