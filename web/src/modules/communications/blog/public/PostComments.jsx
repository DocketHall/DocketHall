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
    <div className="com-divider">
      <div className="between com-form-line">
        <h2 className="card-title">
          Resident Comments ({detail.comments?.length || 0})
        </h2>
        <span className="muted com-meta">
          {COMMENT_POLICY_LABELS[detail.post.effective_comment_policy] || 'Comments'}
        </span>
      </div>

      {detail.post.effective_comment_policy === 'disabled' ? (
        <p className="muted com-intro">Comments are disabled for this post.</p>
      ) : (
        <>
          {detail.comments?.length > 0 ? (
            <div className="stack com-form-line">
              {detail.comments.map((cm) => (
                <div
                  key={cm.id}
                  className="com-tile-wide surface"
                >
                  <div className="between com-tight-row com-meta-line">
                    <strong className="com-body">{cm.author_name}</strong>
                    <span className="muted com-meta">{formatDate(cm.created_at)}</span>
                  </div>
                  <div className="com-comment-text">{cm.body}</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted com-empty">No approved comments yet. Be the first to share a comment below.</p>
          )}

          <CommentForm policy={detail.post.effective_comment_policy} {...commentForm} />
        </>
      )}
    </div>
  );
}
