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
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import { api } from '../../../core/api.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { useToast } from '../../../core/toast.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import type { AgendaComment } from '../types.js';

interface AgendaCommentsPanelProps {
  agendaId: number;
}

export default function AgendaCommentsPanel({ agendaId }: AgendaCommentsPanelProps) {
  const [comments, setComments] = useState<AgendaComment[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const toast = useToast();

  const loadComments = useCallback(async () => {
    setLoading(true);
    setLoadErr('');
    try {
      const list = await api(`/api/agendas/${agendaId}/comments`);
      setComments(Array.isArray(list) ? list : []);
    } catch (e) {
      // What a failed request or upload throws is an Error.
      setLoadErr((e as Error).message || 'Comments could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [agendaId]);

  useEffect(() => {
    loadComments();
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

  async function removeComment(c: AgendaComment) {
    const restore = holdFocus();
    if (!(await confirmAction({
      message: `Delete the public comment by ${c.author_name || c.author_email || 'this resident'}? This cannot be undone. Use Hide to remove it from the public page but keep the record.`,
      confirmLabel: 'Delete Comment',
      danger: true,
    }))) return;
    try {
      await api(`/api/agendas/${agendaId}/comments/${c.id}`, { method: 'DELETE' });
      toast('Comment deleted');
      await loadComments();
      restore();
    } catch (e) {
      toast((e as Error).message || 'Delete failed', 'error');
    }
  }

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
                  <span className={`badge ${c.status === 'hidden' ? 'draft' : 'final'} gap-left`}>
                    {c.status}
                  </span>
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
