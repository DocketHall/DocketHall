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

/** Error raised for a failed API response; `message` is always safe to show. */
export class ApiError extends Error {
  constructor(message, status = 0, detail = undefined) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Turn an API error body into readable text. FastAPI validation errors carry a list
 * of objects in `detail`, which must never reach React or `new Error()` directly.
 * @param {any} data Parsed response body (or a bare `detail` value)
 * @param {string} [fallback]
 * @returns {string}
 */
export function formatApiError(data, fallback = 'Request failed') {
  const detail = data && typeof data === 'object' && !Array.isArray(data) && 'detail' in data ? data.detail : data;
  const one = (d) => {
    if (typeof d === 'string') return d;
    const msg = typeof d?.msg === 'string' ? d.msg : (typeof d?.message === 'string' ? d.message : '');
    return msg.replace(/^Value error,\s*/i, '');
  };
  const text = Array.isArray(detail) ? detail.map(one).filter(Boolean).join('; ') : one(detail);
  return text || fallback;
}

const REAUTH_DETAIL = /^Recent password confirmation required/i;
let _afterWrite = null;

/** Call `fn` after every write the server accepts (see unsavedChanges.js). */
export function setAfterWrite(fn) {
  _afterWrite = fn;
}

let _reauthHandler = null;
let _reauthInFlight = null;

/** Register the dialog that asks for the password again. Returns an unregister function. */
export function setReauthHandler(handler) {
  _reauthHandler = handler;
  return () => {
    if (_reauthHandler === handler) _reauthHandler = null;
  };
}

function _requestReauth() {
  if (!_reauthInFlight) {
    _reauthInFlight = Promise.resolve(_reauthHandler()).finally(() => { _reauthInFlight = null; });
  }
  return _reauthInFlight;
}

async function _needsReauth(r) {
  if (r.status !== 403 || !_reauthHandler || typeof r.clone !== 'function') return false;
  const data = await r.clone().json().catch(() => null);
  return REAUTH_DETAIL.test(typeof data?.detail === 'string' ? data.detail : '');
}

/**
 * Perform an authenticated raw fetch request with CSRF header, 401 session handling,
 * and a password re-confirmation prompt (then one retry) for sensitive actions.
 * @param {string} path
 * @param {Omit<RequestInit, 'body'> & { body?: any, skipAuthRedirect?: boolean, skipReauth?: boolean }} [opts]
 * @returns {Promise<Response>}
 */
export async function apiFetch(path, opts = {}) {
  const { headers: optHeaders, skipAuthRedirect, skipReauth, ...restOpts } = opts;
  const isForm = restOpts.body instanceof FormData;
  const headers = isForm
    ? { 'X-Requested-With': 'fetch', ...(optHeaders || {}) }
    : { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch', ...(optHeaders || {}) };
  const body = (!isForm && restOpts.body !== undefined && restOpts.body !== null && typeof restOpts.body === 'object' && !(restOpts.body instanceof Blob))
    ? JSON.stringify(restOpts.body)
    : restOpts.body;
  const send = () => fetch(path, { credentials: 'same-origin', ...restOpts, headers, body });
  let r = await send();
  if (!skipReauth && await _needsReauth(r) && await _requestReauth()) {
    r = await send();
  }
  if (r.status === 401 && !skipAuthRedirect) {
    clearClientSessionCaches();
    const dest = `${location.pathname || '/app'}${location.search || ''}${location.hash || ''}`;
    location.replace(`/?next=${encodeURIComponent(dest)}`);
    throw new Error('Session expired');
  }
  const method = String(restOpts.method || 'GET').toUpperCase();
  if (r.ok && method !== 'GET' && method !== 'HEAD') _afterWrite?.();
  return r;
}

/**
 * Perform an authenticated JSON or FormData API request.
 * @template [T=any]
 * @param {string} path
 * @param {Omit<RequestInit, 'body'> & { body?: any, skipAuthRedirect?: boolean, skipReauth?: boolean }} [opts]
 *   A plain object `body` is sent as JSON.
 * @returns {Promise<T>}
 */
export async function api(path, opts = {}) {
  const r = await apiFetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    throw new ApiError(formatApiError(data), r.status, data?.detail);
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
  if (!iso) return 'Never';
  if (/^\d{4}-\d{2}-\d{2}$/.test(String(iso))) return formatDateOnly(iso);
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

/**
 * Format the local calendar day of a timestamp. `formatDateOnly` keeps the day as written, which for a
 * UTC timestamp is tomorrow during a US evening.
 * @param {string | null | undefined} iso
 * @param {string} [empty]
 * @returns {string}
 */
export function formatLocalDate(iso, empty = '') {
  const s = String(iso ?? '').trim();
  if (!s) return empty;
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return formatDateOnly(s);
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

/**
 * Format a calendar date (`YYYY-MM-DD`, optionally with a time) without time zone
 * conversion. `new Date('2026-12-21')` is UTC midnight, i.e. Dec 20 in the US.
 * Text that is not an ISO date is returned unchanged.
 * @param {string | null | undefined} value
 * @param {string} [empty]
 * @returns {string}
 */
export function formatDateOnly(value, empty = '') {
  const s = String(value ?? '').trim();
  if (!s) return empty;
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})(?:$|[T ])/);
  if (!m) return s;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
    .toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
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
    : 'badge neutral';
}

async function _downloadZipResponse(res, fallbackFilename, errorPrefix) {
  if (res.status === 401) {
    clearClientSessionCaches();
    location.replace('/');
    return false;
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new ApiError(formatApiError(err, `${errorPrefix} (${res.status})`), res.status);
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
  const res = await apiFetch('/api/backup/export', { skipAuthRedirect: true });
  const downloaded = await _downloadZipResponse(res, 'dockethall_backup.zip', 'Backup export failed');
  if (!downloaded) return;
  if (onAfter) await onAfter();
  if (showToast) showToast('Backup archive downloaded', 'ok');
}

export async function downloadOffsiteSnapshot(objectKey, showToast) {
  const res = await apiFetch(`/api/backup/snapshots/download?key=${encodeURIComponent(objectKey)}`, {
    skipAuthRedirect: true,
  });
  const fallback = String(objectKey || '').split('/').pop() || 'dockethall_backup.zip';
  const downloaded = await _downloadZipResponse(res, fallback, 'Snapshot download failed');
  if (!downloaded) return;
  if (showToast) showToast('Snapshot downloaded', 'ok');
}

/** "$1,234.50" from a dollar amount. */
export function formatMoney(amount) {
  const n = Number(amount) || 0;
  return `${n < 0 ? '-' : ''}$${Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** Rewrites 2027-01-10 inside a sentence from the server as "Jan 10, 2027". */
export function readableDates(text) {
  return String(text ?? '').replace(/(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])/g, (d) => formatDateOnly(d));
}
