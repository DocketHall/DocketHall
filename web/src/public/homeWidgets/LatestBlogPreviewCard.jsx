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

import React, { useEffect, useState } from 'react';
import { formatDate } from '../../core/api.js';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import RichTextContent from '../../core/RichTextContent.jsx';
import { publicOptionalData } from '../../core/publicRequest.js';
import MissingPart from './MissingPart.jsx';

export default function LatestBlogPreviewCard({ enabled, limit = 3, styleMode = 'cards', heading = '', onOpenPost, onViewAll }) {
  const [posts, setPosts] = useState([]);
  const [failed, setFailed] = useState(false);
  const safeLimit = Math.max(1, Math.min(20, Number(limit) || 3));

  useEffect(() => {
    if (!enabled) {
      setPosts([]);
      return;
    }
    publicOptionalData(`/api/blog/public?home_only=true&limit=${safeLimit}`, { posts: [] })
      .then((d) => {
        setPosts(Array.isArray(d?.posts) ? d.posts : []);
        setFailed(false);
      })
      .catch(() => {
        setPosts([]);
        setFailed(true);
      });
  }, [enabled, safeLimit]);

  if (enabled && failed) return <MissingPart>Recent blog posts could not be loaded.</MissingPart>;
  if (!enabled || posts.length === 0) return null;
  const sectionTitle = (heading || '').trim() || 'Latest from the Blog';

  return (
    <div className="card u-mb-0">
      <div className="between card-band">
        <h2 className="u-m-0 u-display-flex u-items-center u-gap-10px">
          <ServiceIcon id="blog" size={18} badge />
          <span>{sectionTitle}</span>
        </h2>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onViewAll}>View All Blog Posts <span aria-hidden="true">→</span></button>
        </div>
      </div>
      {styleMode === 'full' ? (
        <div className="u-display-flex u-dir-column u-gap-100">
          {posts.map((p) => (
            <article
              key={p.id}
              className="u-border-1px-solid-slate-200 u-radius-8px u-p-1rem-1p15rem u-bg-slate-50"
            >
              {p.has_image && (
                <img
                  src={`${p.image_url}?v=${p.updated_at || ''}`}
                  alt={p.image_alt || ''}
                  aria-hidden={p.image_alt ? undefined : 'true'}
                  className="blog-cover-img"
                />
              )}
              <div className="u-display-flex u-gap-40 u-wrap-wrap u-items-center u-mb-35">
                <span className="badge neutral">{p.category_name}</span>
                {p.is_featured && (
                  <span className="badge neutral">Featured</span>
                )}
                <span className="muted u-fs-80">
                  {formatDate(p.publish_at)}
                  {p.author_name ? ` · By ${p.author_name}` : ''}
                </span>
              </div>
              <h3 className="u-m-0-0-p45rem u-fs-125">
                <a
                  href={`/blog/${encodeURIComponent(p.slug)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    onOpenPost(p.slug);
                  }}
                  className="u-text-slate-900 u-text-decoration-none"
                >
                  {p.title}
                </a>
              </h3>
              {p.lead_in && (
                <p className="muted u-m-0-0-p65rem u-fs-100 u-leading-1p5">{p.lead_in}</p>
              )}
              <RichTextContent text={p.body} />
              <div
                className="between u-mt-85 u-pt-60 u-border-top-1px-solid-slate-200 u-gap-50"
              >
                <div className="u-display-flex u-gap-30 u-wrap-wrap u-items-center">
                  {Array.isArray(p.tags) && p.tags.map((t) => (
                    <span key={t} className="badge neutral u-fs-75">#{t}</span>
                  ))}
                  {p.effective_comment_policy !== 'disabled' && (
                    <span className="muted u-fs-80">
                      {p.approved_comment_count} comment{p.approved_comment_count === 1 ? '' : 's'}
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Open Post & Comments: ${p.title}`}
                  onClick={() => onOpenPost(p.slug)}
                >
                  Open Post &amp; Comments <span aria-hidden="true">→</span>
                </button>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-240px-1fr u-gap-75">
          {posts.map((p) => (
            <article
              key={p.id}
              className="u-position-relative u-border-1px-solid-slate-200 u-radius-8px u-p-p75rem-p9rem u-bg-slate-50 u-cursor-pointer u-display-flex u-dir-column u-justify-space-between u-gap-45"
            >
              <div>
                {p.has_image && (
                  <img
                    src={`${p.image_url}?v=${p.updated_at || ''}`}
                    alt={p.image_alt || ''}
                    aria-hidden={p.image_alt ? undefined : 'true'}
                    className="u-w-full u-h-130px u-object-fit-cover u-radius-6px u-mb-55"
                  />
                )}
                <div className="u-display-flex u-gap-35 u-wrap-wrap u-mb-30">
                  <span className="badge neutral">{p.category_name}</span>
                  <span className="muted u-fs-80">{formatDate(p.publish_at)}</span>
                </div>
                <h3 className="u-m-0-0-p25rem u-fw-600 u-fs-100 u-text-slate-900">
                  <button
                    type="button"
                    className="link-btn stretched-card-trigger u-text-inherit u-fw-inherit u-fs-inherit u-text-decoration-none"
                    onClick={() => onOpenPost(p.slug)}
                  >
                    {p.title}
                  </button>
                </h3>
                {p.lead_in && (
                  <div className="muted u-fs-85 u-leading-1p4">{p.lead_in}</div>
                )}
              </div>
              <div className="u-fs-85 u-fw-600 u-text-primary" aria-hidden="true">Read Article →</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
