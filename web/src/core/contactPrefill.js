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

export const KNOWN_CONTACT_STORAGE_KEY = 'dockethall_known_contact';

/**
 * Load known contact details from sessionStorage and merge with authenticated
 * user metadata (WCAG 2.2 SC 3.3.7 Redundant Entry).
 * @param {{ email?: string, first_name?: string, last_name?: string } | null} [me]
 * @returns {{ name: string, email: string, phone: string, address: string, organization: string }}
 */
export function loadKnownContact(me = null) {
  let stored = {};
  try {
    if (typeof sessionStorage !== 'undefined') {
      const raw = sessionStorage.getItem(KNOWN_CONTACT_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') stored = parsed;
      }
    }
  } catch { /* ignore storage errors */ }

  const str = (v) => (typeof v === 'string' ? v.trim() : '');
  const fullName = [str(me?.first_name), str(me?.last_name)].filter(Boolean).join(' ');
  return {
    name: fullName || str(stored.name),
    email: str(me?.email) || str(stored.email),
    phone: str(stored.phone),
    address: str(stored.address),
    organization: str(stored.organization),
  };
}

/**
 * Persist non-empty contact fields in sessionStorage so subsequent forms in
 * the same session auto-populate without re-asking the user.
 * @param {{ name?: string, email?: string, phone?: string, address?: string, organization?: string }} partial
 */
export function saveKnownContact(partial = {}) {
  if (!partial || typeof partial !== 'object') return;
  try {
    if (typeof sessionStorage === 'undefined') return;
    const current = loadKnownContact();
    const next = { ...current };
    for (const key of ['name', 'email', 'phone', 'address', 'organization']) {
      const val = typeof partial[key] === 'string' ? partial[key].trim() : '';
      if (val) next[key] = val;
    }
    sessionStorage.setItem(KNOWN_CONTACT_STORAGE_KEY, JSON.stringify(next));
  } catch { /* ignore storage errors */ }
}
