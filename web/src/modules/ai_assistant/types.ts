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

import type { AssistantActionOut, ConfirmedActionsOut } from '../../core/apiTypes/index.js';

/** The shapes of the assistant's API data and of the conversation on screen. */

/** One value a proposed change will save. */
export interface ActionDetail {
  label: string;
  value: string;
}

/** A change the assistant proposes, as the server sends it, and what became of it once it was decided here. */
export interface PendingAction {
  tool: string;
  args: Record<string, unknown>;
  summary: string;
  title: string;
  visibility: string;
  details: ActionDetail[];
  confirm_token: string;
  /** This and the rest are added on screen. */
  state?: 'confirmed' | 'failed' | 'cancelled';
  outcome?: string;
  route?: string;
  error?: string;
}

/** A change the assistant made. */
export type DoneAction = AssistantActionOut;

/** The answer to a confirmation. */
export type ConfirmReply = ConfirmedActionsOut;

/** The answer to a command. Residents are sent both lists empty. */
export interface CommandReply extends ConfirmReply {
  pending_actions: PendingAction[];
}

/**
 * What a server-sent event carries: "status" and "delta" text, "error" a reason and a status, "reset" nothing,
 * and "done", the last one, the whole reply.
 */
export interface StreamPayload extends Partial<CommandReply> {
  text?: string;
  detail?: string;
  status_code?: number;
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
