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
    <div className="u-mt-150 u-pt-100 u-border-top-1px-solid-slate-200">
      <div className="between u-mb-65">
        <h2 className="u-m-0 u-fs-110">
          Resident Comments ({detail.comments?.length || 0})
        </h2>
        <span className="muted u-fs-80">
          {COMMENT_POLICY_LABELS[detail.post.effective_comment_policy] || 'Comments'}
        </span>
      </div>

      {detail.post.effective_comment_policy === 'disabled' ? (
        <p className="muted u-m-0">Comments are disabled for this post.</p>
      ) : (
        <>
          {detail.comments?.length > 0 ? (
            <div className="u-display-flex u-dir-column u-gap-65 u-mb-110">
              {detail.comments.map((cm) => (
                <div
                  key={cm.id}
                  className="u-p-p75rem-p9rem u-bg-slate-50 u-border-1px-solid-slate-200"
                >
                  <div className="u-display-flex u-justify-space-between u-gap-50 u-mb-25">
                    <strong className="u-fs-90">{cm.author_name}</strong>
                    <span className="muted u-fs-80">{formatDate(cm.created_at)}</span>
                  </div>
                  <div className="u-white-space-pre-wrap u-fs-90 u-leading-1p5">{cm.body}</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted u-m-0-0-1rem">No approved comments yet. Be the first to share a comment below.</p>
          )}

          <CommentForm policy={detail.post.effective_comment_policy} {...commentForm} />
        </>
      )}
    </div>
  );
}
