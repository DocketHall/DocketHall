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
import { formatDate } from '../../../../core/api.js';
import CommentForm from './CommentForm.jsx';

const COMMENT_POLICY_LABELS = {
  disabled: 'Comments Closed',
  moderated: 'Moderated Comments',
  open: 'Open Comments',
};

export default function PostComments({ detail, commentForm }) {
  return (
    <div style={{ marginTop: '1.5rem', paddingTop: '1rem', borderTop: '1px solid var(--cd-slate-200)' }}>
      <div className="between" style={{ marginBottom: '.65rem' }}>
        <h2 style={{ margin: 0, fontSize: '1.1rem' }}>
          Resident Comments ({detail.comments?.length || 0})
        </h2>
        <span className="muted" style={{ fontSize: '.82rem' }}>
          {COMMENT_POLICY_LABELS[detail.post.effective_comment_policy] || 'Comments'}
        </span>
      </div>

      {detail.post.effective_comment_policy === 'disabled' ? (
        <p className="muted" style={{ margin: 0 }}>Comments are disabled for this post.</p>
      ) : (
        <>
          {detail.comments?.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.65rem', marginBottom: '1.1rem' }}>
              {detail.comments.map((cm) => (
                <div
                  key={cm.id}
                  style={{
                    padding: '.75rem .9rem',
                    borderRadius: 8,
                    background: 'var(--cd-slate-50)',
                    border: '1px solid var(--cd-slate-200)',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: '.5rem', marginBottom: '.25rem' }}>
                    <strong style={{ fontSize: '.92rem' }}>{cm.author_name}</strong>
                    <span className="muted" style={{ fontSize: '.8rem' }}>{formatDate(cm.created_at)}</span>
                  </div>
                  <div style={{ whiteSpace: 'pre-wrap', fontSize: '.92rem', lineHeight: 1.5 }}>{cm.body}</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted" style={{ margin: '0 0 1rem' }}>No approved comments yet. Be the first to share a comment below.</p>
          )}

          <CommentForm policy={detail.post.effective_comment_policy} {...commentForm} />
        </>
      )}
    </div>
  );
}
