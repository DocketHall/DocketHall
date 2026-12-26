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

import { ApiError, formatApiError } from './api.js';
import { refusalFallback } from './http.js';
import { publicRequest } from './publicRequest.js';
import type { JsonAnswer } from './types.js';

/**
 * JSON request for the public site: no session redirect, and errors carry readable text.
 */
export async function publicFetch<T = JsonAnswer>(
  url: string,
  { body, fallback = 'Request failed. Please try again.', ...opts }:
    Omit<RequestInit, 'body'> & { body?: unknown; fallback?: string } = {},
): Promise<T> {
  const init: RequestInit = { credentials: 'same-origin', ...opts };
  if (body !== undefined) {
    init.method = 'POST';
    const isForm = body instanceof FormData;
    init.headers = { 'X-Requested-With': 'fetch', ...(isForm ? {} : { 'Content-Type': 'application/json' }) };
    init.body = isForm ? body : JSON.stringify(body);
  }
  let r;
  try {
    r = await publicRequest(url, init);
  } catch {
    throw new ApiError('Network error. Check your connection and try again.');
  }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(formatApiError(data, refusalFallback(r.status) || fallback), r.status, data?.detail);
  if (data === null) throw new ApiError(fallback, r.status);
  return data;
}
