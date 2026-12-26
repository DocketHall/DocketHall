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

/** A post as `/api/blog/public` sends it, with what this card shows. */
interface PreviewPost {
  id: number;
  slug: string;
  title: string;
  lead_in: string;
  body: string;
  tags: string[];
  author_name: string;
  has_image: boolean;
  image_url: string;
  image_alt: string;
  is_featured: boolean;
  publish_at: string | null;
  updated_at: string | null;
  category_name: string;
  effective_comment_policy: string;
  approved_comment_count: number;
}

/** The start of a post's words, without its formatting; empty when it is only pictures. */
function excerpt(body: string) {
  const plain = (body || '')
    .replace(/!\[[^[\]]*\]\([^)[]*\)/g, ' ')
    .replace(/\[([^[\]]*)\]\([^)[]*\)/g, '$1')
    .replace(/\{\/?color(?::[^{}]*)?\}|[#>*_`]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return plain.length > 160 ? `${plain.slice(0, 159).trimEnd()}…` : plain;
}

export default function LatestBlogPreviewCard({ enabled, limit = 3, styleMode = 'cards', heading = '', onOpenPost, onViewAll }: {
  enabled: boolean;
  limit?: number;
  styleMode?: string;
  heading?: string;
  onOpenPost: (slug: string) => void;
  onViewAll: () => void;
}) {
  const [posts, setPosts] = useState<PreviewPost[]>([]);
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
    <div className="card flush-bottom">
      <div className="between card-band">
        <h2 className="icon-row flush">
          <ServiceIcon id="blog" size={18} badge />
          <span>{sectionTitle}</span>
        </h2>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onViewAll}>View All Blog Posts <span aria-hidden="true">→</span></button>
        </div>
      </div>
      {styleMode === 'full' ? (
        <div className="stack-lg">
          {posts.map((p) => (
            <article
              key={p.id}
              className="item surface"
            >
              {p.has_image && (
                <img
                  src={`${p.image_url}?v=${p.updated_at || ''}`}
                  alt={p.image_alt || ''}
                  aria-hidden={p.image_alt ? undefined : 'true'}
                  className="blog-cover-img"
                />
              )}
              <div className="cluster-center gap-below-sm">
                <span className="badge neutral">{p.category_name}</span>
                {p.is_featured && (
                  <span className="badge neutral">Featured</span>
                )}
                <span className="muted small-text">
                  {formatDate(p.publish_at)}
                  {p.author_name ? ` · By ${p.author_name}` : ''}
                </span>
              </div>
              <h3 className="feature-title">
                <a
                  className="text-accent"
                  href={`/blog/${encodeURIComponent(p.slug)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    onOpenPost(p.slug);
                  }}
                >
                  {p.title}
                </a>
              </h3>
              {p.lead_in && (
                <p className="muted lead-text">{p.lead_in}</p>
              )}
              <RichTextContent text={p.body} />
              <div
                className="between divided"
              >
                <div className="cluster-center">
                  {Array.isArray(p.tags) && p.tags.map((t) => (
                    <span key={t} className="badge neutral small-text">#{t}</span>
                  ))}
                  {p.effective_comment_policy !== 'disabled' && (
                    <span className="muted small-text">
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
        <div className="card-grid-auto">
          {posts.map((p) => (
            <article
              key={p.id}
              className="surface box-pad stack anchor clickable"
            >
              <div>
                {p.has_image && (
                  <img
                    src={`${p.image_url}?v=${p.updated_at || ''}`}
                    alt={p.image_alt || ''}
                    aria-hidden={p.image_alt ? undefined : 'true'}
                    className="blog-cover-img blog-card-img"
                  />
                )}
                <div className="cluster gap-below-sm">
                  <span className="badge neutral">{p.category_name}</span>
                  <span className="muted small-text">{formatDate(p.publish_at)}</span>
                </div>
                <h3 className="block-title">
                  <button
                    type="button"
                    className="link-btn stretched-card-trigger"
                    onClick={() => onOpenPost(p.slug)}
                  >
                    {p.title}
                  </button>
                </h3>
                {p.lead_in || excerpt(p.body) ? (
                  <div className="muted small-text">{p.lead_in || excerpt(p.body)}</div>
                ) : p.body && !p.has_image && (
                  <RichTextContent text={p.body} />
                )}
              </div>
              <div className="card-actions text-accent small-strong" aria-hidden="true">Read Article →</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
