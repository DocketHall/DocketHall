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

import { apiFetch, formatApiError } from '../../../core/api.js';
import type { aiHistoryPayload } from '../aiHistory.js';

interface Command {
  text: string;
  history: ReturnType<typeof aiHistoryPayload>;
  currentRoute?: string;
  signal: AbortSignal;
}

/** Post a command, naming the screen it was typed on, and return the open stream. */
export async function sendCommand({ text, history: historyPayload, currentRoute, signal }: Command) {
  // The server refuses more than 120 characters. An emoji, which is two in JavaScript, must not be cut in half.
  const heading = [...(document.querySelector('main h1')?.textContent || '').trim()].slice(0, 120).join('');
  const routePath = String(currentRoute || window.location.pathname + window.location.search).slice(0, 200);
  const resp = await apiFetch('/api/ai/command/stream', {
    method: 'POST',
    signal,
    body: JSON.stringify({
      prompt: text,
      history: historyPayload,
      page_context: { route: routePath, title: heading },
    }),
  });
  if (!resp.ok || !resp.body) {
    const errJson = await resp.json().catch(() => null);
    throw new Error(formatApiError(errJson, `HTTP ${resp.status}`));
  }

  return resp;
}
