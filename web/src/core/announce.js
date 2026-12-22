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

// One polite and one assertive live region for the whole app (WCAG 4.1.3). They are
// mounted empty when this module loads: screen readers skip a region that arrives
// already filled.
const regions = {};
const timers = {};

function region(kind) {
  if (typeof document === 'undefined' || !document.body) return null;
  let el = regions[kind];
  if (!el || !el.isConnected) {
    el = document.createElement('div');
    el.className = 'sr-only';
    el.id = `cd-announcer-${kind}`;
    el.setAttribute('aria-live', kind);
    el.setAttribute('aria-atomic', 'true');
    document.body.appendChild(el);
    regions[kind] = el;
  }
  return el;
}

region('polite');
region('assertive');

/**
 * Speak a short status message to screen reader users.
 * @param {string} message
 * @param {{ assertive?: boolean, delay?: number }} [opts] `delay` debounces rapid
 *   updates such as result counts while the user types.
 */
export function announce(message, { assertive = false, delay = 50 } = {}) {
  const kind = assertive ? 'assertive' : 'polite';
  const el = region(kind);
  if (!el) return;
  clearTimeout(timers[kind]);
  // Clear first so that the same text twice in a row is spoken twice.
  el.textContent = '';
  if (!message) return;
  timers[kind] = setTimeout(() => { el.textContent = String(message); }, delay);
}
