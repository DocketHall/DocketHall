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

// Unsynced inspection drafts are field work that exists nowhere else, and are stored
// per user, so they survive session expiry. fieldWork.js asks about them at sign-out
// and deletes old ones.
const INSPECTOR_KEY_PREFIX = 'dockethall_inspector_';
export const INSPECTOR_DRAFTS_KEY_PREFIX = 'dockethall_inspector_drafts_v2_';

export const PERMIT_PREFILL_STORAGE_KEY = 'dockethall_permit_prefill';
export const KNOWN_CONTACT_STORAGE_KEY = 'dockethall_known_contact';

const SESSION_STORAGE_KEYS = [
  'dockethall_permit_draft_id',
  PERMIT_PREFILL_STORAGE_KEY,
  'civicdesk_permit_prefill',
  KNOWN_CONTACT_STORAGE_KEY,
];

const SHELL_CACHE_NAME = 'dockethall-shell-v1';

/**
 * Clear sensitive client-side session caches (offline inspection queue and parcel
 * copies, permit draft/prefill session storage, and the authenticated app shell
 * cache) on sign-out or session expiry. Unsynced inspection drafts are kept.
 */
export function clearClientSessionCaches() {
  try {
    if (typeof localStorage !== 'undefined') {
      for (let i = localStorage.length - 1; i >= 0; i -= 1) {
        const k = localStorage.key(i);
        if (k && k.startsWith(INSPECTOR_KEY_PREFIX) && !k.startsWith(INSPECTOR_DRAFTS_KEY_PREFIX)) {
          localStorage.removeItem(k);
        }
      }
    }
  } catch { /* ignore storage errors */ }
  try {
    if (typeof sessionStorage !== 'undefined') {
      for (const key of SESSION_STORAGE_KEYS) {
        sessionStorage.removeItem(key);
      }
    }
  } catch { /* ignore storage errors */ }
  try {
    if (typeof caches !== 'undefined' && typeof caches.delete === 'function') {
      Promise.resolve(caches.delete(SHELL_CACHE_NAME)).catch(() => {});
    }
  } catch { /* ignore cache storage errors */ }
}

/**
 * Sign out. Screens use signOutWithFieldWork(), which calls this. Resolves false (keeping the user signed in on screen) if the server did
 * not confirm, so a shared computer never looks signed out when it is not.
 * @returns {Promise<boolean>}
 */
export async function signOut() {
  const r = await fetch('/api/logout', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'X-Requested-With': 'fetch' },
  }).catch(() => null);
  if (!r || (!r.ok && r.status !== 401)) return false;
  clearClientSessionCaches();
  return true;
}
