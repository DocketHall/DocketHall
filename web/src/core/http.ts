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
import type { JsonAnswer } from './types.js';

/** fetch's options, where a plain object `body` is sent as JSON. */
export type ApiOptions = Omit<RequestInit, 'body'> & { body?: unknown; skipAuthRedirect?: boolean; skipReauth?: boolean };

/** Error raised for a failed API response; `message` is always safe to show. */
export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status = 0, detail: unknown = undefined) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

const STOCK_MESSAGES: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^Field required$/i, () => 'This is required'],
  [/^String should have at most (\d+) characters?$/i, (m) => `Use ${m[1]} characters or fewer`],
  [/^String should have at least (\d+) characters?$/i, (m) => (m[1] === '1' ? 'This is required' : `Enter at least ${m[1]} characters`)],
  [/^Input should be less than or equal to (.+)$/i, (m) => `Must be ${m[1]} or less`],
  [/^Input should be greater than or equal to (.+)$/i, (m) => `Must be ${m[1]} or more`],
  [/^Input should be less than (.+)$/i, (m) => `Must be less than ${m[1]}`],
  [/^Input should be greater than (.+)$/i, (m) => `Must be more than ${m[1]}`],
  [/^Input should be a valid integer/i, () => 'Enter a whole number'],
  [/^Input should be a valid (number|decimal)/i, () => 'Enter a number'],
  [/^Input should be a valid (date|datetime)/i, () => 'Enter a valid date'],
  [/^Input should be a valid time/i, () => 'Enter a valid time'],
  [/^Input should be a valid (string|boolean|list|dictionary)/i, () => 'This value is not valid'],
];

/**
 * Reword the validation library's stock English ("Input should be less than or equal to 180")
 * in plain terms. Messages the server wrote itself pass through unchanged.
 * `stock` is true when the text does not say which field it means.
 */
export function plainValidationMessage(msg: string): { text: string; stock: boolean } {
  const text = String(msg || '').replace(/^Value error,\s*/i, '');
  for (const [pattern, reword] of STOCK_MESSAGES) {
    const m = text.match(pattern);
    if (m) return { text: reword(m), stock: true };
  }
  return { text, stock: false };
}

/** The field a validation error is about, from its `loc` path: `['body', 'date_observed']` gives "Date observed". */
export function fieldNameFromLoc(loc: unknown) {
  const parts = (Array.isArray(loc) ? loc : [])
    .filter((part): part is string => typeof part === 'string' && part !== 'body' && part !== 'query');
  const last = parts[parts.length - 1] || '';
  const words = last.replace(/_/g, ' ').trim();
  return words ? words[0].toUpperCase() + words.slice(1) : '';
}

/**
 * Turn an API error body into readable text. FastAPI validation errors carry a list
 * of objects in `detail`, which must never reach React or `new Error()` directly.
 * A stock message is given the name of its field, so a banner or toast still says what to fix.
 * @param data Parsed response body (or a bare `detail` value)
 */
export function formatApiError(data: unknown, fallback = 'Request failed'): string {
  const detail = data && typeof data === 'object' && !Array.isArray(data) && 'detail' in data ? data.detail : data;
  const one = (d: JsonAnswer) => {
    if (typeof d === 'string') return d;
    const msg = typeof d?.msg === 'string' ? d.msg : (typeof d?.message === 'string' ? d.message : '');
    const { text, stock } = plainValidationMessage(msg);
    const field = stock ? fieldNameFromLoc(d?.loc) : '';
    return field ? `${field}: ${text[0].toLowerCase()}${text.slice(1)}` : text;
  };
  const text = Array.isArray(detail) ? [...new Set(detail.map(one).filter(Boolean))].join('; ') : one(detail);
  return text || fallback;
}

/**
 * An error for checks a form makes itself, in the shape the server uses, so FormError shows
 * and marks them the same way: `validationError([{ loc: ['body', 'latitude'], msg: '…' }])`.
 */
/** What to say when a refusal has no words of its own, as when the web server turns an upload away before the app sees it. */
export function refusalFallback(status: number) {
  return status === 413 ? 'The file is too large.' : undefined;
}

export function validationError(detail: { loc: string[]; msg: string }[]) {
  return new ApiError(formatApiError({ detail }), 0, detail);
}

const REAUTH_DETAIL = /^Recent password confirmation required/i;
let _afterWrite: (() => unknown) | null = null;

/** Call `fn` after every write the server accepts (see unsavedChanges.js). */
export function setAfterWrite(fn: (() => unknown) | null) {
  _afterWrite = fn;
}

let _reauthHandler: (() => unknown) | null = null;
let _reauthInFlight: Promise<unknown> | null = null;

/** Register the dialog that asks for the password again. Returns an unregister function. */
export function setReauthHandler(handler: () => unknown) {
  _reauthHandler = handler;
  return () => {
    if (_reauthHandler === handler) _reauthHandler = null;
  };
}

function _requestReauth() {
  if (!_reauthInFlight) {
    // _needsReauth has just found a handler.
    _reauthInFlight = Promise.resolve(_reauthHandler!()).finally(() => { _reauthInFlight = null; });
  }
  return _reauthInFlight;
}

async function _needsReauth(r: Response) {
  if (r.status !== 403 || !_reauthHandler || typeof r.clone !== 'function') return false;
  const data = await r.clone().json().catch(() => null);
  return REAUTH_DETAIL.test(typeof data?.detail === 'string' ? data.detail : '');
}

/** Headers and body to send: a plain object goes as JSON; forms and blobs go as they are. */
function _encodeRequest(rawBody: unknown, optHeaders: HeadersInit | undefined) {
  const isForm = rawBody instanceof FormData;
  const headers = isForm
    ? { 'X-Requested-With': 'fetch', ...(optHeaders || {}) }
    : { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch', ...(optHeaders || {}) };
  const body = (!isForm && rawBody !== undefined && rawBody !== null && typeof rawBody === 'object' && !(rawBody instanceof Blob))
    ? JSON.stringify(rawBody)
    : rawBody;
  return { headers, body: body as BodyInit | null | undefined };  // whatever else was given, fetch gets as it is
}

let _signInHolds = 0;

/**
 * Stop a 401 from leaving the page until the returned function is called. A restore signs everyone
 * out, so any other request made while it runs is refused, and leaving then would cut off its answer.
 */
export function holdSignInRedirect() {
  _signInHolds += 1;
  let held = true;
  return () => {
    if (held) _signInHolds -= 1;
    held = false;
  };
}

/** The session is over: forget what was cached and go to sign in, then back here. */
function _leaveForSignIn() {
  clearClientSessionCaches();
  const dest = `${location.pathname || '/app'}${location.search || ''}${location.hash || ''}`;
  location.replace(`/?next=${encodeURIComponent(dest)}`);
  throw new Error('Session expired');
}

/**
 * Perform an authenticated raw fetch request with CSRF header, 401 session handling,
 * and a password re-confirmation prompt (then one retry) for sensitive actions.
 */
export async function apiFetch(path: string, opts: ApiOptions = {}): Promise<Response> {
  const { headers: optHeaders, skipAuthRedirect, skipReauth, ...restOpts } = opts;
  const { headers, body } = _encodeRequest(restOpts.body, optHeaders);
  const send = () => fetch(path, { credentials: 'same-origin', ...restOpts, headers, body });
  let r = await send();
  if (!skipReauth && await _needsReauth(r) && await _requestReauth()) {
    r = await send();
  }
  if (r.status === 401 && !skipAuthRedirect && !_signInHolds) {
    _leaveForSignIn();
  }
  const method = String(restOpts.method || 'GET').toUpperCase();
  if (r.ok && method !== 'GET' && method !== 'HEAD') _afterWrite?.();
  return r;
}

/**
 * Perform an authenticated JSON or FormData API request.
 */
export async function api<T = JsonAnswer>(path: string, opts: ApiOptions = {}): Promise<T> {
  const r = await apiFetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    throw new ApiError(formatApiError(data, refusalFallback(r.status)), r.status, data?.detail);
  }
  return data;
}
