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

/**
 * The only module that listens for address changes or writes the address bar. Screens subscribe
 * here, each naming the changes it follows, so the answer to "what reacts to Back?" is one search.
 */

/** Fired after an in-app navigation, which the browser itself reports to nobody. */
export const APP_NAVIGATED_EVENT = 'dockethall:navigated';

/**
 * Call `handler` on Back and Forward.
 * `hash`: links to a #fragment too. `app`: moves made with `announceNavigation` too.
 * Returns a function that stops listening.
 */
export function onLocationChange(
  handler: (event: Event) => void, { hash = false, app = false }: { hash?: boolean; app?: boolean } = {},
): () => void {
  const events = ['popstate', ...(hash ? ['hashchange'] : []), ...(app ? [APP_NAVIGATED_EVENT] : [])];
  for (const name of events) window.addEventListener(name, handler);
  return () => {
    for (const name of events) window.removeEventListener(name, handler);
  };
}

/** Call `handler` when only the #fragment changes. Returns a stop function. */
export function onHashChange(handler: (event: HashChangeEvent) => void) {
  window.addEventListener('hashchange', handler);
  return () => window.removeEventListener('hashchange', handler);
}

/**
 * See Back and Forward before any screen does, to be able to stop them.
 * Returns a function that stops listening.
 */
export function beforeBackForward(handler: (event: PopStateEvent) => void): () => void {
  window.addEventListener('popstate', handler, true);
  return () => window.removeEventListener('popstate', handler, true);
}

let shown = '';

/** The address of what is on screen. Back changes the address bar first, and the screen only if nothing holds it. */
export const addressOnScreen = () => shown;

/** Say that the screen shows what the address bar names. Both functions below do so themselves. */
export function noteAddress() {
  shown = `${window.location.pathname}${window.location.search}${window.location.hash}`;
}

/** Add a history entry. Nothing is told; see `announceNavigation`. */
export const URL_PUSHED_EVENT = 'dockethall:url-pushed';

export function pushUrl(url: string) {
  window.history.pushState(null, '', url);
  noteAddress();
  window.dispatchEvent(new CustomEvent(URL_PUSHED_EVENT));
}

/** Change the address of the current history entry. */
export function replaceUrl(url: string, state: unknown = null) {
  window.history.replaceState(state, '', url);
  noteAddress();
}

export function announceNavigation() {
  window.dispatchEvent(new CustomEvent(APP_NAVIGATED_EVENT));
}
