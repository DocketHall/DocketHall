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
      <div className="u-display-flex u-gap-45 u-wrap-wrap u-items-center u-mb-45">
        <span className="badge neutral">{detail.post.category_name}</span>
        {detail.post.is_featured && (
          <span className="badge neutral">Featured</span>
        )}
        {detail.post.computed_status !== 'published' && (
          <span className="badge disabled">{detail.post.computed_status}</span>
        )}
        <span className="muted u-fs-85">
          {formatDate(detail.post.publish_at)}
          {detail.post.author_name ? ` · By ${detail.post.author_name}` : ''}
        </span>
      </div>

      <h2 ref={headingRef} tabIndex={-1} className="u-m-0-0-p6rem u-fs-145">{detail.post.title}</h2>

      {detail.post.lead_in && (
        <p className="u-fs-103 u-text-slate-600 u-leading-1p5 u-m-0-0-p85rem">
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
        <div className="u-display-flex u-gap-35 u-wrap-wrap u-mt-100 u-pt-85 u-border-top-1px-solid-slate-200">
          <span className="muted u-fs-82">Tags:</span>
          {detail.post.tags.map((t) => (
            <button
              key={t}
              type="button"
              className="btn sm u-fs-78 u-p-p15rem-p45rem"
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
