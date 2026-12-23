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
import RichTextContent from '../../../core/RichTextContent.jsx';
import PostComments from './PostComments.jsx';

export default function PostArticle({ detail, headingRef, onTag, commentForm }) {
  return (
    <article>
      <div className="u-display-flex u-gap-0p45rem u-flex-wrap-wrap u-align-items-center u-margin-bottom-0p45rem">
        <span className="badge neutral">{detail.post.category_name}</span>
        {detail.post.is_featured && (
          <span className="badge neutral">Featured</span>
        )}
        {detail.post.computed_status !== 'published' && (
          <span className="badge disabled">{detail.post.computed_status}</span>
        )}
        <span className="muted u-font-size-0p85rem">
          {formatDate(detail.post.publish_at)}
          {detail.post.author_name ? ` · By ${detail.post.author_name}` : ''}
        </span>
      </div>

      <h2 ref={headingRef} tabIndex={-1} className="u-margin-0-0-0p6rem u-font-size-1p45rem">{detail.post.title}</h2>

      {detail.post.lead_in && (
        <p className="u-font-size-1p03rem u-color-slate-600 u-line-height-1p5 u-margin-0-0-0p85rem">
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
        <div className="u-display-flex u-gap-0p35rem u-flex-wrap-wrap u-margin-top-1rem u-padding-top-0p85rem u-border-top-1px-solid-slate-200">
          <span className="muted u-font-size-0p82rem">Tags:</span>
          {detail.post.tags.map((t) => (
            <button
              key={t}
              type="button"
              className="btn sm u-font-size-0p78rem u-padding-0p15rem-0p45rem"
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
