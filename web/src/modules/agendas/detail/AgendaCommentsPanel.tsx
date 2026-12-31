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

import React, { useCallback, useEffect, useState } from 'react';
import StatusBadge from '../../../core/StatusBadge.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import type { StaffComment } from '../types.js';
import type { StaffAgendaCommentOut } from '../../../core/apiTypes/index.js';

interface AgendaCommentsPanelProps {
  agendaId: number;
  /** Residents cannot comment on a draft, so there is nothing to say while there is no comment. */
  draft?: boolean;
}

export default function AgendaCommentsPanel({ agendaId, draft = false }: AgendaCommentsPanelProps) {
  const [comments, setComments] = useState<StaffComment[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const toast = useToast();

  const loadComments = useCallback(async () => {
    setLoading(true);
    setLoadErr('');
    try {
      const list = await api<StaffAgendaCommentOut[]>(`/api/agendas/${agendaId}/comments`);
      setComments(Array.isArray(list) ? list : []);
    } catch (e) {
      // What a failed request or upload throws is an Error.
      setLoadErr((e as Error).message || 'Comments could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [agendaId]);

  useEffect(() => {
    void loadComments();
  }, [loadComments]);

  async function setStatus(commentId: number, status: string) {
    try {
      await api(`/api/agendas/${agendaId}/comments/${commentId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      toast(`Comment ${status}`);
      const restore = holdFocus();
      await loadComments();
      restore();
    } catch (e) {
      toast((e as Error).message || 'Update failed', 'error');
    }
  }

  async function removeComment(c: StaffComment) {
    const restore = holdFocus();
    try {
      await api(`/api/agendas/${agendaId}/comments/${c.id}`, { method: 'DELETE' });
      toast('Comment deleted');
      await loadComments();
      restore();
    } catch (e) {
      toast((e as Error).message || 'Delete failed', 'error');
    }
  }

  if (draft && !comments.length && !loadErr) return null;

  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="card-title">Online Public Comments ({comments.length})</h2>
        <button type="button" className="btn sm" onClick={loadComments}>Refresh</button>
      </div>
      {loading && !comments.length ? (
        <LoadingSkeleton variant="table" label="Loading comments…" />
      ) : loadErr ? (
        <LoadError message={loadErr} onRetry={loadComments} />
      ) : !comments.length ? (
        <EmptyState>No online public comments have been submitted for this meeting.</EmptyState>
      ) : (
        <div className="stack-md">
          {comments.map((c) => (
            <div key={c.id} className="box-pad panel">
              <div className="between">
                <div>
                  <strong>{c.author_name || c.author_email || 'Resident'}</strong>
                  {c.author_username && c.author_username !== c.author_name && (
                    <span className="muted gap-left small-text">Account: {c.author_username}</span>
                  )}
                  {c.item_title && <span className="muted gap-left small-text">Re: {c.item_title}</span>}
                  <StatusBadge kind="agenda_comment_status" status={c.status} className="gap-left" />
                </div>
                <div className="actions">
                  {c.status === 'approved' ? (
                    <button type="button" className="btn sm" aria-label={`Hide comment by ${c.author_name || c.id}`} data-focus-key={`comment-status-${c.id}`} onClick={() => setStatus(c.id, 'hidden')}>Hide</button>
                  ) : (
                    <button type="button" className="btn sm" aria-label={`Approve comment by ${c.author_name || c.id}`} data-focus-key={`comment-status-${c.id}`} onClick={() => setStatus(c.id, 'approved')}>Approve</button>
                  )}
                  <button type="button" className="btn sm" aria-label={`Delete comment by ${c.author_name || c.id}`} data-focus-group="comment-delete" onClick={() => removeComment(c)}>Delete</button>
                </div>
              </div>
              <div className="keep-lines small-text">{c.body}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
