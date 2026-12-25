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

/** The shapes of the assistant's API data and of the conversation on screen. */

/** One value a proposed change will save. */
export interface ActionDetail {
  label: string;
  value: string;
}

/** A change the assistant proposes, and what became of it once it was decided. */
export interface PendingAction {
  tool?: string;
  args?: Record<string, unknown>;
  summary?: string;
  title?: string;
  visibility?: string;
  details?: ActionDetail[];
  confirm_token?: string;
  state?: 'confirmed' | 'failed' | 'cancelled';
  outcome?: string;
  route?: string;
  error?: string;
}

/** A change the assistant made. */
export interface DoneAction {
  tool?: string;
  summary: string;
  route?: string;
}

/** The answer to a command or a confirmation. */
export interface CommandReply {
  reply?: string;
  actions?: DoneAction[];
  pending_actions?: PendingAction[];
}

/** What a server-sent event carries. The last one, "done", carries the whole reply. */
export interface StreamPayload extends CommandReply {
  text?: string;
  detail?: string;
}

/** One turn of a conversation. */
export interface ChatTurn {
  role: 'user' | 'assistant';
  text?: string;
  statusText?: string;
  streaming?: boolean;
  isError?: boolean;
  actions?: DoneAction[];
  pendingActions?: PendingAction[];
}
