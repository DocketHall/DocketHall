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

import React, { type Ref } from 'react';
import type { BlogPost, PostDetail } from '../types.js';
import type { useCommentForm } from './useCommentForm.js';
import LoadingSkeleton from '../../../../core/LoadingSkeleton.jsx';
import PostArticle from './PostArticle.jsx';

interface PostViewProps {
  detail: PostDetail | null;
  postPending: boolean;
  detailError: string;
  loadPostDetail: () => unknown;
  headingRef: Ref<HTMLHeadingElement>;
  copyMsg: string;
  copyPostLink: () => void;
  canEdit: boolean;
  onEdit: (post: BlogPost) => void;
  onBack: () => void;
  onTag: (tag: string) => void;
  commentForm: ReturnType<typeof useCommentForm>;
}

export default function PostView({
  detail,
  postPending,
  detailError,
  loadPostDetail,
  headingRef,
  copyMsg,
  copyPostLink,
  canEdit,
  onEdit,
  onBack,
  onTag,
  commentForm,
}: PostViewProps) {
  return (
    <div className="card flush-bottom">
      <div className="between gap-below">
        <button type="button" className="btn sm" onClick={onBack}>
          <span aria-hidden="true">←</span> Back to All Posts
        </button>
        <div className="actions">
          {copyMsg && <span className="muted small-text">{copyMsg}</span>}
          <button type="button" className="btn sm" onClick={copyPostLink}>
            Copy Link
          </button>
          {canEdit && detail?.post && (
            <button type="button" className="btn sm primary" onClick={() => onEdit(detail.post!)}>
              Edit This Post
            </button>
          )}
        </div>
      </div>

      {postPending ? (
        <LoadingSkeleton variant="table" label="Loading article…" />
      ) : detailError ? (
        <div role="alert" className="error-msg">
          This article could not be loaded: {detailError}{' '}
          <button type="button" className="btn sm" onClick={() => loadPostDetail()}>Try Again</button>
        </div>
      ) : !detail?.post ? (
        <h2 ref={headingRef} tabIndex={-1} className="panel-title">This blog post could not be found.</h2>
      ) : (
        <PostArticle
          detail={detail as PostDetail & { post: BlogPost } /* checked above */}
          headingRef={headingRef}
          onTag={onTag}
          commentForm={commentForm}
        />
      )}
    </div>
  );
}
