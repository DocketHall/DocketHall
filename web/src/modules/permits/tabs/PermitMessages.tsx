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

import React, { useMemo, useState } from 'react';
import { api, formatDate, readableDates } from '../../../core/api.js';
import EmptyState from '../../../core/EmptyState.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { useToast } from '../../../core/toast.jsx';
import { codesInWords } from '../statuses.js';
import type { ActivityEntry, PermitDetail, PermitMessage } from '../detailTypes.js';

type FeedEntry = { key: string; created_at: string | null } & (
  { kind: 'message'; item: PermitMessage } | { kind: 'log'; item: ActivityEntry }
);

/** Messages between the applicant and staff, and for staff the activity log too. */
export default function PermitMessages({ permit, isManager, busy, setBusy, onUpdated }: {
  permit: PermitDetail; isManager?: boolean; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const [messageError, setMessageError] = useState<unknown>(null);
  const [msgText, setMsgText] = useState('');
  const [msgInternal, setMsgInternal] = useState(false);
  const [feedMode, setFeedMode] = useState('messages'); // 'messages' | 'all'

  const messages = useMemo(() => permit.messages || [], [permit.messages]);
  const logs = useMemo(() => permit.activity_log || [], [permit.activity_log]);

  const combinedFeed = useMemo((): FeedEntry[] => {
    if (feedMode === 'messages' || !isManager) {
      return messages.map((m) => ({ kind: 'message' as const, key: `m-${m.id}`, created_at: m.created_at, item: m }));
    }
    const items: FeedEntry[] = [
      ...messages.map((m): FeedEntry => ({ kind: 'message', key: `m-${m.id}`, created_at: m.created_at, item: m })),
      ...logs.map((l): FeedEntry => ({ kind: 'log', key: `l-${l.id}`, created_at: l.created_at, item: l })),
    ];
    items.sort((a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')));
    return items;
  }, [feedMode, isManager, messages, logs]);

  return (
    <div className="card">
      <div className="between section-heading">
        <h2>Messages{isManager ? ' & Activity Log' : ''}</h2>
        {isManager && (
          <div className="actions">
            <button aria-pressed={feedMode === 'messages'}
              type="button"
              className={`btn sm${feedMode === 'messages' ? ' active' : ''}`}
              onClick={() => setFeedMode('messages')}
            >
              Messages ({messages.length})
            </button>
            <button aria-pressed={feedMode === 'all'}
              type="button"
              className={`btn sm${feedMode === 'all' ? ' active' : ''}`}
              onClick={() => setFeedMode('all')}
            >
              All Activity ({messages.length + logs.length})
            </button>
          </div>
        )}
      </div>

      <div className="list-grid gap-below">
        {!combinedFeed.length ? (
          <EmptyState>No messages yet.</EmptyState>
        ) : combinedFeed.map((entry) => {
          if (entry.kind === 'log') {
            const l = entry.item;
            return (
              <div
                key={entry.key}
                className="between surface box-pad-sm small-text"
              >
                <span>
                  <span className="badge neutral tag">{codesInWords(l.action)}</span>
                  <strong>{l.actor || 'system'}</strong>
                  {l.note && <span className="muted"> — {readableDates(codesInWords(l.note))}</span>}
                </span>
                <span className="muted">{formatDate(l.created_at)}</span>
              </div>
            );
          }
          const m = entry.item;
          return (
            <div
              key={entry.key}
              className={`${m.is_internal ? 'box-warn' : 'surface'} box-pad-sm`}
            >
              <div className="between gap-below-sm">
                <span>
                  <strong>{m.sender_username}</strong> ({m.sender_role})
                  {m.is_internal && <span className="badge draft">Internal Staff Note</span>}
                </span>
                <span className="muted">{formatDate(m.created_at)}</span>
              </div>
              <div className="small-text preserve-lines">{m.body}</div>
            </div>
          );
        })}
      </div>

      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setMessageError(null);
          if (!msgText.trim()) return;
          setBusy(true);
          try {
            const updated = await api<PermitDetail>(`/api/permits/${permit.id}/messages`, {
              method: 'POST',
              body: JSON.stringify({ body: msgText.trim(), is_internal: isManager && msgInternal }),
            });
            if (updated.message_emailed !== undefined) {
              showToast(updated.message_emailed
                ? 'Message sent and emailed to the applicant'
                : 'Message saved on the permit, but not emailed: there is no address to use, or email is off. Contact the applicant another way.',
              updated.message_emailed ? 'ok' : 'error');
            }
            setMsgText('');
            setMsgInternal(false);
            onUpdated(updated);
          } catch (err) {
            setMessageError(err);
          } finally {
            setBusy(false);
          }
        }}
      >
        <FormError error={messageError} />
        <div className="field">
          <label className="labelled-field">
            <span>Write a message (required)</span>
            <textarea aria-label="Write a message (required)" rows={2} required placeholder="Write a message (required)..." name="body" value={msgText} onChange={(e) => setMsgText(e.target.value)} />
          </label>
        </div>
        <div className="between">
          {isManager ? (
            <label className="check-label">
              <input type="checkbox" checked={msgInternal} onChange={(e) => setMsgInternal(e.target.checked)} />
              <span>Internal staff-only note (hidden from applicant)</span>
            </label>
          ) : <span />}
          <BusyButton type="submit" className="btn sm primary" busy={busy}>Send Message</BusyButton>
        </div>
      </form>
    </div>
  );
}
