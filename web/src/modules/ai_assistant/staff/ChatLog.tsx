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

import React, { type Ref } from 'react';
import type { ChatTurn } from '../types.js';
import ChatMessage from './ChatMessage.jsx';
import type { Decide } from './PendingActions.jsx';

interface ChatLogProps {
  listRef: Ref<HTMLDivElement>;
  chatEndRef: Ref<HTMLDivElement>;
  messages: ChatTurn[];
  busy: boolean;
  thinking: boolean;
  outsideSites: string[];
  handleConfirm: Decide;
  handleCancel: Decide;
  onNavigate?: (route: string) => void;
}

export default function ChatLog({ listRef, chatEndRef, messages, busy, thinking, outsideSites, handleConfirm, handleCancel, onNavigate }: ChatLogProps) {
  return (
  <div
    ref={listRef}
    className="stack-md box-pad surface scroll-y svc-ai-log"
  >
    {messages.length === 0 ? (
      <div className="muted small-text">
        Ask me to perform admin tasks, such as:
        <ul className="note-list">
          <li>&ldquo;Create an agenda entitled Special Meeting for December 1 at 6pm&rdquo;</li>
          <li>&ldquo;Post a notice about leaf pickup next Monday&rdquo;</li>
          <li>&ldquo;Add a backlog todo to review snowplowing contract&rdquo;</li>
        </ul>
      </div>
    ) : (
        messages.map((m, i) => (
          <ChatMessage
            key={i}
            message={m}
            index={i}
            busy={busy}
            outsideSites={outsideSites}
            handleConfirm={handleConfirm}
            handleCancel={handleCancel}
            onNavigate={onNavigate}
          />
        ))
    )}
    {thinking && (
      <div className="ai-thinking-bubble">
        <span className="ai-thinking-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </span>
        <span>Thinking…</span>
      </div>
    )}
    <div ref={chatEndRef} />
  </div>
  );
}
