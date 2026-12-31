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

const RESUME_KEY = 'dockethall_verify_email';
const RESUME_URL = '/?confirm_email=1';

/**
 * The one-time code of an emailed link, and the address without it.
 *
 * It follows the `#`, which browsers do not send, so it reaches no server log. Links in older emails have it
 * after the `?`.
 * @returns the code to set a new password, or to confirm an email address; `rest` is null when the address is no such link
 */
export function emailedCodeIn({ pathname, search, hash }: { pathname: string; search: string; hash: string }) {
  const query = new URLSearchParams(search);
  const inFragment = /^#(?:reset|verify_email)=/.test(hash);
  const fragment = new URLSearchParams(inFragment ? hash.slice(1) : '');
  const code = (name: string) => (fragment.get(name) || query.get(name) || '').trim();
  const found = { reset: code('reset'), verify: code('verify_email') };
  if (query.has('confirm_email')) {
    try {
      found.verify = found.verify || sessionStorage.getItem(RESUME_KEY) || '';
      sessionStorage.removeItem(RESUME_KEY);
    } catch { /* without storage the person opens the link again */ }
  }
  const names = ['reset', 'verify_email', 'confirm_email'];
  if (!inFragment && !names.some((name) => query.has(name))) return { ...found, rest: null };
  names.forEach((name) => query.delete(name));
  return { ...found, rest: `${pathname}${query.size ? `?${query}` : ''}${inFragment ? '' : hash}` };
}

/** Take the code out of the address the visitor came in on, before the site starts. */
export function takeEmailedCode() {
  const found = emailedCodeIn(window.location);
  // eslint-disable-next-line no-restricted-syntax -- The router starts after this, and must not see the code.
  if (found.rest !== null) window.history.replaceState(null, '', found.rest);
  return found;
}

/** Keep the code in this browser tab while its owner signs in. Returns the address to come back to. */
export function keepForAfterSignIn(verifyToken: string) {
  try {
    sessionStorage.setItem(RESUME_KEY, verifyToken);
  } catch { /* without storage the person opens the link again */ }
  return RESUME_URL;
}
