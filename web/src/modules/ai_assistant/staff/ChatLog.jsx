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

import React from 'react';
import ChatMessage from './ChatMessage.jsx';

export default function ChatLog({ listRef, chatEndRef, messages, busy, thinking, handleConfirm, handleCancel, onNavigate }) {
  return (
  <div
    ref={listRef}
    style={{
      flex: 1,
      minHeight: '170px',
      maxHeight: '320px',
      overflowY: 'auto',
      padding: '.75rem',
      display: 'flex',
      flexDirection: 'column',
      gap: '.55rem',
      background: 'var(--cd-slate-50)',
    }}
  >
    {messages.length === 0 ? (
      <div className="muted" style={{ fontSize: '.82rem', lineHeight: 1.45 }}>
        Ask me to perform admin tasks, such as:
        <ul style={{ margin: '.35rem 0 0 1.1rem', padding: 0 }}>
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
