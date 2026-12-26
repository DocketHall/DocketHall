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

// One polite and one assertive live region for the page, and for each open dialog (WCAG 4.1.3).
// They are mounted empty before there is anything to say: screen readers skip a region that arrives
// already filled. Each message is its own line, so that one never erases another
// that has not been spoken yet.
const LINE_LIFETIME = 7000;  // long enough to be spoken; then it is out of the reading order

// VoiceOver drops a message that comes after the focus moves, as when a confirmation closes, but before it
// has said where the focus is now. That took it 100 ms as a rule and
// 939 ms at most, in 142 recorded tries. A slower computer can still take longer, so what people must not miss
// should not depend on this alone.
const FOCUS_REST = 1200;  // ms

type Politeness = 'polite' | 'assertive';

const waiting = new Map<string, ReturnType<typeof setTimeout>>();
let focusMovedAt = -FOCUS_REST;

/** The dialog on top, if any. VoiceOver says nothing from outside an open modal dialog. */
const openDialog = () => [...document.querySelectorAll('[aria-modal="true"]')].at(-1);

function region(kind: Politeness, host: Element = openDialog() || document.body) {
  if (!host) return null;
  let el = host.querySelector<HTMLElement>(`:scope > [data-announcer="${kind}"]`);
  if (!el) {
    el = document.createElement('div');
    el.className = 'sr-only';
    if (host === document.body) el.id = `cd-announcer-${kind}`;
    el.dataset.announcer = kind;
    el.setAttribute('aria-live', kind);
    el.setAttribute('aria-atomic', 'false');
    el.setAttribute('aria-relevant', 'additions');
    host.appendChild(el);
  }
  return el;
}

/** Give the page, or a dialog as it opens, its empty regions. */
export function addAnnouncer(host: Element = document.body) {
  region('polite', host);
  region('assertive', host);
}

if (typeof document !== 'undefined') {
  addAnnouncer();
  document.addEventListener('focusin', () => { focusMovedAt = performance.now(); }, true);
}

function addLine(kind: Politeness, message: string, topic = '') {
  const el = typeof document === 'undefined' ? null : region(kind);
  if (!el) return;  // the page has gone since the message was sent
  const line = document.createElement('div');
  line.textContent = message;
  line.dataset.topic = topic;
  el.appendChild(line);
  setTimeout(() => line.remove(), LINE_LIFETIME);
}

/**
 * Speak a short status message to screen reader users.
 * @param opts Messages with the same
 *   `topic` replace each other while they wait, such as result counts while the user types; an
 *   empty message then cancels the one waiting, and takes away what was already said on the topic,
 *   for when it is no longer true. Messages without a topic are always spoken.
 */
export function announce(
  message: string, { assertive = false, delay = 50, topic }: { assertive?: boolean; delay?: number; topic?: string } = {},
) {
  const kind = assertive ? 'assertive' : 'polite';
  if (typeof document === 'undefined' || !region(kind)) return;
  // Without a topic, only the same words are the same message: a toast and its form may both report it.
  const key = topic ? `topic:${topic}` : `${kind}:${message}`;
  clearTimeout(waiting.get(key));
  waiting.delete(key);
  if (!message) {
    document.querySelectorAll<HTMLElement>('[data-announcer] > [data-topic]').forEach((line) => {
      if (topic && line.dataset.topic === topic) line.remove();
    });
    return;
  }
  const speak = () => {
    const rested = performance.now() - focusMovedAt;
    if (rested >= 0 && rested < FOCUS_REST) {  // below zero, the clock was changed
      waiting.set(key, setTimeout(speak, FOCUS_REST - rested));
      return;
    }
    waiting.delete(key);
    addLine(kind, String(message), topic);
  };
  waiting.set(key, setTimeout(speak, delay));
}

/** Forget the messages that have not been spoken yet, so that one test does not speak in the next. */
export function cancelWaitingMessages() {
  waiting.forEach((timer) => clearTimeout(timer));
  waiting.clear();
}
