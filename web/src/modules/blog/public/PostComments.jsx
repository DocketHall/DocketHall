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
import { formatDate } from '../../../core/api.js';
import CommentForm from './CommentForm.jsx';

const COMMENT_POLICY_LABELS = {
  disabled: 'Comments Closed',
  moderated: 'Moderated Comments',
  open: 'Open Comments',
};

export default function PostComments({ detail, commentForm }) {
  return (
    <div className="u-margin-top-1p5rem u-padding-top-1rem u-border-top-1px-solid-slate-200">
      <div className="between u-margin-bottom-0p65rem">
        <h2 className="u-margin-0 u-font-size-1p1rem">
          Resident Comments ({detail.comments?.length || 0})
        </h2>
        <span className="muted u-font-size-0p82rem">
          {COMMENT_POLICY_LABELS[detail.post.effective_comment_policy] || 'Comments'}
        </span>
      </div>

      {detail.post.effective_comment_policy === 'disabled' ? (
        <p className="muted u-margin-0">Comments are disabled for this post.</p>
      ) : (
        <>
          {detail.comments?.length > 0 ? (
            <div className="u-display-flex u-flex-direction-column u-gap-0p65rem u-margin-bottom-1p1rem">
              {detail.comments.map((cm) => (
                <div
                  key={cm.id}
                  style={{
                    padding: '.75rem .9rem',
                    borderRadius: 8,
                    background: 'var(--c-slate-50)',
                    border: '1px solid var(--c-slate-200)',
                  }}
                >
                  <div className="u-display-flex u-justify-content-space-between u-gap-0p5rem u-margin-bottom-0p25rem">
                    <strong className="u-font-size-0p92rem">{cm.author_name}</strong>
                    <span className="muted u-font-size-0p8rem">{formatDate(cm.created_at)}</span>
                  </div>
                  <div className="u-white-space-pre-wrap u-font-size-0p92rem u-line-height-1p5">{cm.body}</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted u-margin-0-0-1rem">No approved comments yet. Be the first to share a comment below.</p>
          )}

          <CommentForm policy={detail.post.effective_comment_policy} {...commentForm} />
        </>
      )}
    </div>
  );
}
