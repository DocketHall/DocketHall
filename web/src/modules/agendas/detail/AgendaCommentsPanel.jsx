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

export default function AgendaCommentsPanel({ agendaId }) {
  const [comments, setComments] = useState([]);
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
      setLoadErr(e.message || 'Comments could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [agendaId]);

  useEffect(() => {
    loadComments();
  }, [loadComments]);

  async function setStatus(commentId, status) {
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
      toast(e.message || 'Update failed', 'error');
    }
  }

  async function removeComment(c) {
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
      toast(e.message || 'Delete failed', 'error');
    }
  }

  return (
    <div className="card agd-section">
      <div className="between agd-group">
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
            <div key={c.id} className="agd-box agd-outlined">
              <div className="between agd-line">
                <div>
                  <strong>{c.author_name || c.author_email || 'Resident'}</strong>
                  {c.author_username && c.author_username !== c.author_name && (
                    <span className="muted agd-inline-meta agd-meta">Account: {c.author_username}</span>
                  )}
                  {c.item_title && <span className="muted agd-inline-meta agd-meta">Re: {c.item_title}</span>}
                  <span className={`badge ${c.status === 'hidden' ? 'draft' : 'final'} agd-inline-meta`}>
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
              <div className="agd-prose agd-body">{c.body}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
