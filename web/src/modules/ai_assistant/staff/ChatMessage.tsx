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
import { MarkdownMessage } from '../../../core/MarkdownMessage.jsx';
import PendingActions, { type Decide, type ReplyWithChanges } from './PendingActions.jsx';
import type { ChatTurn } from '../types.js';

interface ChatMessageProps {
  message: ChatTurn;
  index: number;
  busy: boolean;
  outsideSites: string[];
  handleConfirm: Decide;
  handleCancel: Decide;
  onNavigate?: (route: string) => void;
}

export default function ChatMessage({ message: m, index: i, busy, outsideSites, handleConfirm, handleCancel, onNavigate }: ChatMessageProps) {
  return (
    <div
            style={{
        alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
        maxWidth: '88%',
        padding: '.48rem .7rem',
        borderRadius: '8px',
        fontSize: '.84rem',
        lineHeight: 1.4,
        background: m.role === 'user' ? 'var(--cd-navy)' : (m.isError ? 'var(--cd-red-50)' : 'var(--cd-white)'),
        color: m.role === 'user' ? 'var(--cd-white)' : (m.isError ? 'var(--cd-red-800)' : 'var(--cd-slate-900)'),
        border: m.role === 'user' ? 'none' : `1px solid ${m.isError ? 'var(--cd-red-200)' : 'var(--cd-slate-200)'}`,
      }}
    >
      <span className="sr-only">{m.role === 'user' ? 'You said: ' : 'Assistant said: '}</span>
      {m.role === 'user' || m.isError ? (
        <div className="wrap-anywhere keep-lines">{m.text}</div>
      ) : m.streaming && !m.text ? (
        <div className="muted">{m.statusText || 'Thinking…'}</div>
      ) : (
        <MarkdownMessage text={m.text} allowStaffLinks outsideSites={outsideSites} />
      )}
      {Array.isArray(m.pendingActions) && m.pendingActions.length > 0 && (
        <PendingActions message={m as ReplyWithChanges /* checked on the line above */} index={i} busy={busy} handleConfirm={handleConfirm} handleCancel={handleCancel} onNavigate={onNavigate} />
      )}
      {Array.isArray(m.actions) && m.actions.length > 0 && (
        <div className="cluster gap-above-sm">
          {m.actions.map((act, j) => (
            act.route ? (
              <button
                key={j}
                type="button"
                className="btn sm"
                onClick={() => onNavigate?.(act.route!)}
              >
                Open &rarr;
              </button>
            ) : null
          ))}
        </div>
      )}
    </div>
  );
}
