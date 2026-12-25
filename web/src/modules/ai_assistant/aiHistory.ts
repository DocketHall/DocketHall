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

import type { ChatTurn } from './types.js';

// The server refuses a request over these limits (AiCommandIn in api/app/ai_assistant/routes.py).
const MAX_MESSAGES = 20;
const MAX_CHARS = 2000;

/** What became of the changes a message proposed. It names no records, because residents write some of their titles. */
const outcomes = (m: ChatTurn) => (m.pendingActions || [])
  .filter((pa) => pa.state)
  .map((pa) => `\n(${String(pa.tool).replaceAll('_', ' ')}: ${pa.state})`)
  .join('');

const historyText = (m: ChatTurn) => {
  const added = outcomes(m).slice(0, MAX_CHARS / 2);
  return String(m.text).slice(0, MAX_CHARS - added.length) + added;
};

/** Recent chat turns in the shape and size the assistant API accepts. */
export function aiHistoryPayload(messages: ChatTurn[]) {
  return messages
    .filter((m) => !m.isError && String(m.text || '').trim())
    .slice(-MAX_MESSAGES)
    .map((m) => ({ role: m.role === 'assistant' ? 'model' : 'user', text: historyText(m) }));
}
