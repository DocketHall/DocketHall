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

import { INSPECTOR_DRAFTS_KEY_PREFIX, signOut } from './api.js';
import { confirmAction } from './ConfirmDialog.jsx';
import { fieldPhotoStore } from '../modules/permits/fieldPhotoStore.js';

/** Inspection work left on a device by someone who has not come back for it is deleted after this long. */
export const FIELD_WORK_MAX_AGE_DAYS = 30;
const MAX_AGE_MS = FIELD_WORK_MAX_AGE_DAYS * 24 * 60 * 60 * 1000;

/** Separates staff members (and sites) that share a browser. */
export function inspectorScope(me) {
  const host = typeof location !== 'undefined' ? (location.host || 'default') : 'default';
  return `${host}_${me?.id != null ? String(me.id) : 'anon'}`;
}

function readDrafts(key) {
  try {
    const val = JSON.parse(localStorage.getItem(key) || '{}');
    return val && typeof val === 'object' ? val : {};
  } catch {
    return {};
  }
}

/** Inspections and photos this user saved on this device that the server does not have yet. */
export async function pendingFieldWork(me) {
  if (me?.id == null) return { inspections: 0, photos: 0 };
  const scope = inspectorScope(me);
  const drafts = Object.values(readDrafts(INSPECTOR_DRAFTS_KEY_PREFIX + scope));
  const photos = await fieldPhotoStore.list(scope).catch(() => []);
  return {
    inspections: drafts.length,
    photos: photos.length + drafts.reduce((n, d) => n + (d?.photos?.length || 0), 0),
  };
}

export async function discardFieldWork(me) {
  const scope = inspectorScope(me);
  localStorage.removeItem(INSPECTOR_DRAFTS_KEY_PREFIX + scope);
  for (const photo of await fieldPhotoStore.list(scope)) await fieldPhotoStore.remove(photo.id);
}

/**
 * Delete inspection work older than FIELD_WORK_MAX_AGE_DAYS that belongs to anyone except
 * the signed-in user, whose own work is still waiting to be sent. Work saved by versions that
 * recorded no date is dated now, so it expires later.
 */
export async function expireFieldWork(me) {
  const now = Date.now();
  const own = me?.id != null ? inspectorScope(me) : null;
  const expired = (iso) => now - Date.parse(iso) > MAX_AGE_MS;
  const undated = (iso) => Number.isNaN(Date.parse(iso));
  const stamp = new Date(now).toISOString();
  try {
    const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i));
    for (const key of keys) {
      if (!key?.startsWith(INSPECTOR_DRAFTS_KEY_PREFIX) || key === INSPECTOR_DRAFTS_KEY_PREFIX + own) continue;
      const kept = Object.entries(readDrafts(key))
        .filter(([, d]) => d && !expired(d.saved_at))
        .map(([id, d]) => [id, undated(d.saved_at) ? { ...d, saved_at: stamp } : d]);
      if (kept.length) localStorage.setItem(key, JSON.stringify(Object.fromEntries(kept)));
      else localStorage.removeItem(key);
    }
  } catch { /* storage unavailable */ }
  try {
    for (const photo of await fieldPhotoStore.listAll()) {
      if (photo.scope === own) continue;
      if (expired(photo.savedAt)) await fieldPhotoStore.remove(photo.id);
      else if (undated(photo.savedAt)) await fieldPhotoStore.put({ ...photo, savedAt: stamp });
    }
  } catch { /* photo storage unavailable */ }
}

const count = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;

/**
 * Sign out, first asking what to do with inspection work that exists only on this device.
 * @returns {Promise<'signed-out' | 'cancelled' | 'failed'>}
 */
export async function signOutWithFieldWork(me) {
  const { inspections, photos } = await pendingFieldWork(me);
  let discard = false;
  if (inspections || photos) {
    const what = [inspections && count(inspections, 'inspection draft'), photos && count(photos, 'photo')].filter(Boolean).join(' and ');
    const choice = await confirmAction({
      title: 'Inspection work has not been sent',
      message: `${what} saved on this device, including any signatures, have not reached the server. `
        + `Keep them to send after you next sign in here (they are deleted after ${FIELD_WORK_MAX_AGE_DAYS} days). `
        + 'On a shared device, delete them or stay signed in and sync first.',
      confirmLabel: 'Keep and sign out',
      extraLabel: 'Delete and sign out',
      cancelLabel: 'Stay signed in',
      danger: false,
    });
    if (!choice) return 'cancelled';
    discard = choice === 'extra';
  }
  if (!await signOut()) return 'failed';
  if (discard) {
    await discardFieldWork(me).catch(() => {
      window.alert('You are signed out, but the inspection work could not be deleted. Clear this site\'s data in the browser settings to remove it.');
    });
  }
  return 'signed-out';
}
