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

export const ROLE_LABELS = {
  admin: 'Admin',
  council_member: 'Council Member',
  admin_staff: 'Administrative Staff',
  non_admin_staff: 'Non-Administrative Staff',
  applicant: 'Applicant / Citizen',
  read_only: 'Read-Only',
};

export function isStaffRole(role) {
  return Boolean(role && role !== 'applicant' && role !== 'read_only');
}

const INSPECTOR_LOCAL_STORAGE_KEYS = [
  'dockethall_inspector_queue_cache_v1',
  'dockethall_inspector_parcels_v1',
  'dockethall_inspector_drafts_v1',
];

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
 * Clear sensitive client-side session caches (offline field inspector data,
 * permit draft/prefill session storage, and the authenticated app shell cache)
 * on sign-out or session expiry.
 */
export function clearClientSessionCaches() {
  try {
    if (typeof localStorage !== 'undefined') {
      for (const key of INSPECTOR_LOCAL_STORAGE_KEYS) {
        localStorage.removeItem(key);
      }
      for (let i = localStorage.length - 1; i >= 0; i -= 1) {
        const k = localStorage.key(i);
        if (k && k.startsWith('dockethall_inspector_')) {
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
 * Perform an authenticated raw fetch request with CSRF header and 401 session handling.
 * @param {string} path
 * @param {RequestInit & { skipAuthRedirect?: boolean }} [opts]
 * @returns {Promise<Response>}
 */
export async function apiFetch(path, opts = {}) {
  const { headers: optHeaders, skipAuthRedirect, ...restOpts } = opts;
  const isForm = restOpts.body instanceof FormData;
  const headers = isForm
    ? { 'X-Requested-With': 'fetch', ...(optHeaders || {}) }
    : { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch', ...(optHeaders || {}) };
  const body = (!isForm && restOpts.body !== undefined && restOpts.body !== null && typeof restOpts.body === 'object' && !(restOpts.body instanceof Blob))
    ? JSON.stringify(restOpts.body)
    : restOpts.body;
  const r = await fetch(path, { credentials: 'same-origin', ...restOpts, headers, body });
  if (r.status === 401 && !skipAuthRedirect) {
    clearClientSessionCaches();
    const dest = `${location.pathname || '/app'}${location.search || ''}${location.hash || ''}`;
    location.replace(`/?next=${encodeURIComponent(dest)}`);
    throw new Error('Session expired');
  }
  return r;
}

/**
 * Perform an authenticated JSON or FormData API request.
 * @template [T=any]
 * @param {string} path
 * @param {RequestInit} [opts]
 * @returns {Promise<T>}
 */
export async function api(path, opts = {}) {
  const r = await apiFetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const msg = Array.isArray(data.detail)
      ? data.detail.map(d => d.msg || JSON.stringify(d)).join('; ')
      : (typeof data.detail === 'string' ? data.detail : (data.detail ? JSON.stringify(data.detail) : 'Request failed'));
    throw new Error(msg || 'Request failed');
  }
  return data;
}

/**
 * Check whether a user holds a specific permission (or wildcard `*`).
 * @param {import('./types.js').UserPayload | null | undefined} user
 * @param {string} perm
 * @returns {boolean}
 */
export function hasPermission(user, perm) {
  if (!user) return false;
  const perms = user.permissions || [];
  if (perms.includes('*')) return true;
  return Array.isArray(perm) ? perm.some((p) => perms.includes(p)) : perms.includes(perm);
}

/**
 * Format an ISO timestamp for local display.
 * @param {string | null | undefined} iso
 * @returns {string}
 */
export function formatDate(iso) {
  return iso ? new Date(iso).toLocaleString() : 'Never';
}

export function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function toTimeInputValue(str) {
  const s = (str || '').trim();
  if (/^\d{2}:\d{2}$/.test(s)) return s;
  const m = s.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (!m) return '';
  let h = parseInt(m[1], 10);
  const ap = m[3].toUpperCase();
  if (ap === 'PM' && h < 12) h += 12;
  if (ap === 'AM' && h === 12) h = 0;
  return `${String(h).padStart(2, '0')}:${m[2]}`;
}

/**
 * Format 24-hour `HH:MM` time as 12-hour `h:MM AM/PM`.
 * @param {string | null | undefined} str
 * @returns {string}
 */
export function formatTime12h(str) {
  const s = (str || '').trim();
  const m = s.match(/^(\d{2}):(\d{2})$/);
  if (!m) return s;
  const h24 = parseInt(m[1], 10);
  const h12 = h24 % 12 || 12;
  return `${h12}:${m[2]} ${h24 < 12 ? 'AM' : 'PM'}`;
}

/**
 * Format a byte count into KB or MB.
 * @param {number} bytes
 * @returns {string}
 */
export function formatSize(bytes) {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function categoryBadgeClass(catName, configuredCategories = []) {
  const cfg = configuredCategories.find(c => c.name === catName);
  return (cfg?.warn_on_leave || String(catName || '').toLowerCase().startsWith('finalized'))
    ? 'badge active'
    : 'badge draft';
}

async function _downloadZipResponse(res, fallbackFilename, errorPrefix) {
  if (res.status === 401) {
    clearClientSessionCaches();
    location.replace('/');
    return false;
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `${errorPrefix} (${res.status})`);
  }
  const cd = res.headers.get('Content-Disposition') || '';
  const m = cd.match(/filename="?([^"]+)"?/i);
  const filename = m ? m[1] : fallbackFilename;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return true;
}

export async function downloadBackupArchive(onAfter, showToast) {
  const res = await fetch('/api/backup/export', { credentials: 'same-origin' });
  const downloaded = await _downloadZipResponse(res, 'dockethall_backup.zip', 'Backup export failed');
  if (!downloaded) return;
  if (onAfter) await onAfter();
  if (showToast) showToast('Backup archive downloaded', 'ok');
}

export async function downloadOffsiteSnapshot(objectKey, showToast) {
  const res = await fetch(`/api/backup/snapshots/download?key=${encodeURIComponent(objectKey)}`, {
    credentials: 'same-origin',
  });
  const fallback = String(objectKey || '').split('/').pop() || 'dockethall_backup.zip';
  const downloaded = await _downloadZipResponse(res, fallback, 'Snapshot download failed');
  if (!downloaded) return;
  if (showToast) showToast('Snapshot downloaded', 'ok');
}
