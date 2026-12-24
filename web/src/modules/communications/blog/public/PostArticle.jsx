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
import RichTextContent from '../../../../core/RichTextContent.jsx';
import PostComments from './PostComments.jsx';

export default function PostArticle({ detail, headingRef, onTag, commentForm }) {
  return (
    <article>
      <div className="cluster-center com-meta-line">
        <span className="badge neutral">{detail.post.category_name}</span>
        {detail.post.is_featured && (
          <span className="badge neutral">Featured</span>
        )}
        {detail.post.computed_status !== 'published' && (
          <span className="badge disabled">{detail.post.computed_status}</span>
        )}
        <span className="muted com-detail">
          {formatDate(detail.post.publish_at)}
          {detail.post.author_name ? ` · By ${detail.post.author_name}` : ''}
        </span>
      </div>

      <h2 ref={headingRef} tabIndex={-1} className="com-article-title">{detail.post.title}</h2>

      {detail.post.lead_in && (
        <p className="com-lead">
          {detail.post.lead_in}
        </p>
      )}

      {detail.post.has_image && (
        <img
          src={`${detail.post.image_url}?v=${detail.post.updated_at || ''}`}
          alt={detail.post.image_alt || ''}
          className="blog-cover-img"
        />
      )}

      <RichTextContent text={detail.post.body} />

      {Array.isArray(detail.post.tags) && detail.post.tags.length > 0 && (
        <div className="com-tags com-divider">
          <span className="muted com-meta">Tags:</span>
          {detail.post.tags.map((t) => (
            <button
              key={t}
              type="button"
              className="btn sm com-mini"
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
