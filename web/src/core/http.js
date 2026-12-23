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

import { clearClientSessionCaches } from './session.js';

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
