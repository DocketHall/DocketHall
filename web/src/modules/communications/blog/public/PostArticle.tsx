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
import StatusBadge from '../../../../core/StatusBadge.jsx';
import Tag from '../../../../core/Tag.jsx';
import type { BlogPost, PostDetail } from '../types.js';
import type { useCommentForm } from './useCommentForm.js';
import { formatDate } from '../../../../core/api.js';
import RichTextContent from '../../../../core/RichTextContent.jsx';
import PostComments from './PostComments.jsx';

interface PostArticleProps {
  /** Shown only for an article that was found. */
  detail: PostDetail & { post: BlogPost };
  headingRef: Ref<HTMLHeadingElement>;
  onTag: (tag: string) => void;
  commentForm: ReturnType<typeof useCommentForm>;
}

export default function PostArticle({ detail, headingRef, onTag, commentForm }: PostArticleProps) {
  return (
    <article>
      <div className="cluster-center gap-below-sm">
        <Tag>{detail.post.category_name}</Tag>
        {detail.post.is_featured && (
          <Tag>Featured</Tag>
        )}
        {detail.post.computed_status !== 'published' && (
          <StatusBadge kind="post_state" status={detail.post.computed_status} />
        )}
        <span className="muted small-text">
          {formatDate(detail.post.publish_at)}
          {detail.post.author_name ? ` · By ${detail.post.author_name}` : ''}
        </span>
      </div>

      <h2 ref={headingRef} tabIndex={-1} className="feature-title">{detail.post.title}</h2>

      {detail.post.lead_in && (
        <p className="muted lead-text">
          {detail.post.lead_in}
        </p>
      )}

      {detail.post.has_image && (
        <img
          src={`${detail.post.image_url}?v=${detail.post.updated_at || ''}`}
          alt={detail.post.image_alt || ''}
          className="com-cover"
        />
      )}

      <RichTextContent text={detail.post.body} />

      {Array.isArray(detail.post.tags) && detail.post.tags.length > 0 && (
        <div className="cluster divided">
          <span className="muted small-text">Tags:</span>
          {detail.post.tags.map((t) => (
            <button
              key={t}
              type="button"
              className="btn sm"
              onClick={() => onTag(t)}
            >
              #{t}
            </button>
          ))}
        </div>
      )}

      <PostComments detail={detail} commentForm={commentForm} />
    </article>
  );
}
