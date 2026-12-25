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

import { TAB_USER_KEY, forgetKnownContact, isKnownContactOf } from './contactPrefill.js';
import { publicRequest } from './publicRequest.js';
import type { UserPayload } from './types.js';

type Who = { id?: number | string | null; email?: string } | null | undefined;

// Unsynced inspection drafts are field work that exists nowhere else, and are stored
// per user, so they survive session expiry. fieldWork.js asks about them at sign-out
// and deletes old ones.
const INSPECTOR_KEY_PREFIX = 'dockethall_inspector_';
export const INSPECTOR_DRAFTS_KEY_PREFIX = 'dockethall_inspector_drafts_v2_';

export const PERMIT_PREFILL_STORAGE_KEY = 'dockethall_permit_prefill';

const SESSION_STORAGE_KEYS = [
  'dockethall_permit_draft_id',
  PERMIT_PREFILL_STORAGE_KEY,
  TAB_USER_KEY,
  'dockethall_pay_return', // public/payBills/payReturn.js
];

const SHELL_CACHE_NAME = 'dockethall-shell-v1';

/** Remove the inspection queue and parcel copies kept for offline use, except those of `scope`. */
function removeInspectorCopies(scope = '') {
  try {
    if (typeof localStorage !== 'undefined') {
      for (let i = localStorage.length - 1; i >= 0; i -= 1) {
        const k = localStorage.key(i);
        if (k && k.startsWith(INSPECTOR_KEY_PREFIX) && !k.startsWith(INSPECTOR_DRAFTS_KEY_PREFIX)
          && !(scope && k.endsWith(`_${scope}`))) {
          localStorage.removeItem(k);
        }
      }
    }
  } catch { /* ignore storage errors */ }
}

/** `sameEmail`: contact details typed under this address are the same person's, so they stay. */
function clearTabData(sameEmail = '') {
  if (!isKnownContactOf(sameEmail)) forgetKnownContact();
  try {
    if (typeof sessionStorage !== 'undefined') {
      for (const key of SESSION_STORAGE_KEYS) {
        sessionStorage.removeItem(key);
      }
    }
  } catch { /* ignore storage errors */ }
}

/** Separates staff members (and sites) that share a browser. */
export function inspectorScope(me: Who) {
  const host = typeof location !== 'undefined' ? (location.host || 'default') : 'default';
  return `${host}_${me?.id != null ? String(me.id) : 'anon'}`;
}

/**
 * Remove what earlier users of this browser left behind. Call it when the server has said who is
 * signed in (null for nobody), never when it could not be reached: an inspector may be offline.
 * Unsynced inspection drafts are kept.
 */
export function forgetOtherUsers(me: Who) {
  const user = me?.id != null ? inspectorScope(me) : '';
  removeInspectorCopies(user);
  try {
    const before = sessionStorage.getItem(TAB_USER_KEY) || '';
    if (before === user) return;
    // Somebody who filled in a form and then signed in keeps what they typed; nobody else sees it.
    clearTabData(before ? '' : me?.email);
    if (user) sessionStorage.setItem(TAB_USER_KEY, user);
  } catch { /* ignore storage errors */ }
}

/**
 * For pages anyone may open: the signed-in user, or null for nobody. Rejects when the server
 * cannot say. Also removes what earlier users of this browser left behind.
 */
export async function loadSignedInUser(): Promise<UserPayload | null> {
  const r = await publicRequest('/api/me', { credentials: 'same-origin' });
  if (!r.ok && r.status !== 401) throw new Error(`The server answered ${r.status}.`);
  const user = r.ok ? await r.json() : null;
  forgetOtherUsers(user);
  return user;
}

/**
 * Clear sensitive client-side session caches (offline inspection queue and parcel
 * copies, permit draft/prefill session storage, and the authenticated app shell
 * cache) on sign-in, sign-out or session expiry. Unsynced inspection drafts are kept.
 * `signingInAs` is the email address just used to sign in. Contact details typed under that same address are kept.
 */
export function clearClientSessionCaches({ signingInAs = '' } = {}) {
  removeInspectorCopies();
  clearTabData(signingInAs);
  try {
    if (typeof caches !== 'undefined' && typeof caches.delete === 'function') {
      Promise.resolve(caches.delete(SHELL_CACHE_NAME)).catch(() => {});
    }
  } catch { /* ignore cache storage errors */ }
}

/**
 * Sign out. Screens use signOutWithFieldWork(), which calls this. Resolves false (keeping the user signed in on screen) if the server did
 * not confirm, so a shared computer never looks signed out when it is not.
 */
export async function signOut(): Promise<boolean> {
  const r = await fetch('/api/logout', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'X-Requested-With': 'fetch' },
  }).catch(() => null);
  if (!r || (!r.ok && r.status !== 401)) return false;
  clearClientSessionCaches();
  return true;
}
