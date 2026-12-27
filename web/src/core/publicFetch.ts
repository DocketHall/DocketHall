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

import { ApiError, formatApiError, noteWrite, refusalFallback } from './http.js';
import type { JsonAnswer } from './types.js';

type PublicOptions = Omit<RequestInit, 'body'> & {
  /** Sent as JSON, or as it is when it is a FormData. Sent with POST unless `method` says otherwise. */
  body?: unknown;
  /** What to say when the server gives no reason. */
  fallback?: string;
  /** False for a request that saves nothing of what was typed, such as a check. */
  saves?: boolean;
};

/** Send a request for a public page. What comes back was accepted; anything else is thrown as an ApiError. */
export async function publicStream(
  url: string, { body, fallback = 'Request failed. Please try again.', headers, saves = true, ...opts }: PublicOptions = {},
): Promise<Response> {
  const init: RequestInit = { credentials: 'same-origin', ...opts };
  if (body !== undefined) init.method ??= 'POST';
  const isForm = body instanceof FormData;
  if (init.method) {
    init.headers = { 'X-Requested-With': 'fetch', ...(body === undefined || isForm ? {} : { 'Content-Type': 'application/json' }), ...headers };
  }
  if (body !== undefined) init.body = isForm ? body : JSON.stringify(body);
  let r;
  try {
    r = await fetch(url, init);
  } catch (err) {
    if (init.signal?.aborted) throw err; // the page itself stopped asking
    throw new ApiError('Network error. Check your connection and try again.');
  }
  if (saves) noteWrite(r, init.method);
  if (r.ok) return r;
  const data = await r.json().catch(() => null);
  const refused = new ApiError(formatApiError(data, refusalFallback(r.status) || fallback), r.status, data?.detail);
  refused.needsCode = Boolean(r.headers?.get('X-TOTP-Required'));
  throw refused;
}

/**
 * The one way public pages call the server. Unlike `api()`, a 401 never sends the visitor to sign in.
 * Resolves to the JSON of the answer. `ifRefused` is the answer for content that a city may turn off: it stands in
 * for a refusal, but a fault of the server or the network is still thrown, so that the page can say what is missing.
 */
export async function publicFetch<T = JsonAnswer>(
  url: string, { ifRefused, ...opts }: PublicOptions & { ifRefused?: T } = {},
): Promise<T> {
  let r;
  try {
    r = await publicStream(url, opts);
  } catch (err) {
    const status = err instanceof ApiError ? err.status || 0 : 0;
    if (ifRefused !== undefined && status >= 400 && status < 500) return ifRefused;
    throw err;
  }
  const data = await r.json().catch(() => undefined);
  if (data === undefined) throw new ApiError(opts.fallback || 'Request failed. Please try again.', r.status);
  return data;
}
