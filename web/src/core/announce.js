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
// already filled. Each message is its own line, so that one never erases another
// that has not been spoken yet.
const LINE_LIFETIME = 7000;  // long enough to be spoken; then it is out of the reading order

const regions = {};
const waiting = new Map();

function region(kind) {
  if (typeof document === 'undefined' || !document.body) return null;
  let el = regions[kind];
  if (!el || !el.isConnected) {
    el = document.createElement('div');
    el.className = 'sr-only';
    el.id = `cd-announcer-${kind}`;
    el.setAttribute('aria-live', kind);
    el.setAttribute('aria-atomic', 'false');
    el.setAttribute('aria-relevant', 'additions');
    document.body.appendChild(el);
    regions[kind] = el;
  }
  return el;
}

region('polite');
region('assertive');

function addLine(kind, message) {
  const el = region(kind);
  if (!el) return;  // the page has gone since the message was sent
  const line = document.createElement('div');
  line.textContent = message;
  el.appendChild(line);
  setTimeout(() => line.remove(), LINE_LIFETIME);
}

/**
 * Speak a short status message to screen reader users.
 * @param {string} message
 * @param {{ assertive?: boolean, delay?: number, topic?: string }} [opts] Messages with the same
 *   `topic` replace each other while they wait, such as result counts while the user types; an
 *   empty message then cancels the one waiting. Messages without a topic are always spoken.
 */
export function announce(message, { assertive = false, delay = 50, topic } = {}) {
  const kind = assertive ? 'assertive' : 'polite';
  if (!region(kind)) return;
  // Without a topic, only the same words are the same message: a toast and its form may both report it.
  const key = topic ? `topic:${topic}` : `${kind}:${message}`;
  clearTimeout(waiting.get(key));
  waiting.delete(key);
  if (!message) return;
  waiting.set(key, setTimeout(() => {
    waiting.delete(key);
    addLine(kind, String(message));
  }, delay));
}
