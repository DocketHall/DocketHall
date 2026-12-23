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
    <div className="card" style={{ marginBottom: 0 }}>
      <div className="between card-band">
        <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 10 }}>
          <ServiceIcon id="blog" size={18} badge />
          <span>{sectionTitle}</span>
        </h2>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS<span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" onClick={onViewAll}>View All Blog Posts <span aria-hidden="true">→</span></button>
        </div>
      </div>
      {styleMode === 'full' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {posts.map((p) => (
            <article
              key={p.id}
              style={{
                border: '1px solid var(--cd-slate-200)',
                borderRadius: 8,
                padding: '1rem 1.15rem',
                background: 'var(--cd-slate-50)',
              }}
            >
              {p.has_image && (
                <img
                  src={`${p.image_url}?v=${p.updated_at || ''}`}
                  alt={p.image_alt || ''}
                  aria-hidden={p.image_alt ? undefined : 'true'}
                  className="blog-cover-img"
                />
              )}
              <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center', marginBottom: '.35rem' }}>
                <span className="badge neutral">{p.category_name}</span>
                {p.is_featured && (
                  <span className="badge neutral">Featured</span>
                )}
                <span className="muted" style={{ fontSize: '.82rem' }}>
                  {formatDate(p.publish_at)}
                  {p.author_name ? ` · By ${p.author_name}` : ''}
                </span>
              </div>
              <h3 style={{ margin: '0 0 .45rem', fontSize: '1.22rem' }}>
                <a
                  href={`/blog/${encodeURIComponent(p.slug)}`}
                  onClick={(e) => {
                    e.preventDefault();
                    onOpenPost(p.slug);
                  }}
                  style={{ color: 'var(--cd-slate-900)', textDecoration: 'none' }}
                >
                  {p.title}
                </a>
              </h3>
              {p.lead_in && (
                <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.96rem', lineHeight: 1.5 }}>{p.lead_in}</p>
              )}
              <RichTextContent text={p.body} />
              <div
                className="between"
                style={{ marginTop: '.85rem', paddingTop: '.6rem', borderTop: '1px solid var(--cd-slate-200)', gap: '.5rem' }}
              >
                <div style={{ display: 'flex', gap: '.3rem', flexWrap: 'wrap', alignItems: 'center' }}>
                  {Array.isArray(p.tags) && p.tags.map((t) => (
                    <span key={t} className="badge neutral" style={{ fontSize: '.74rem' }}>#{t}</span>
                  ))}
                  {p.effective_comment_policy !== 'disabled' && (
                    <span className="muted" style={{ fontSize: '.82rem' }}>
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
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.75rem' }}>
          {posts.map((p) => (
            <article
              key={p.id}
              style={{
                position: 'relative',
                border: '1px solid var(--cd-slate-200)',
                borderRadius: 8,
                padding: '.75rem .9rem',
                background: 'var(--cd-slate-50)',
                cursor: 'pointer',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '.45rem',
              }}
            >
              <div>
                {p.has_image && (
                  <img
                    src={`${p.image_url}?v=${p.updated_at || ''}`}
                    alt={p.image_alt || ''}
                    aria-hidden={p.image_alt ? undefined : 'true'}
                    style={{ width: '100%', height: 130, objectFit: 'cover', borderRadius: 6, marginBottom: '.55rem' }}
                  />
                )}
                <div style={{ display: 'flex', gap: '.35rem', flexWrap: 'wrap', marginBottom: '.3rem' }}>
                  <span className="badge neutral">{p.category_name}</span>
                  <span className="muted" style={{ fontSize: '.78rem' }}>{formatDate(p.publish_at)}</span>
                </div>
                <h3 style={{ margin: '0 0 .25rem', fontWeight: 600, fontSize: '.98rem', color: 'var(--cd-slate-900)' }}>
                  <button
                    type="button"
                    className="link-btn stretched-card-trigger"
                    onClick={() => onOpenPost(p.slug)}
                    style={{ color: 'inherit', fontWeight: 'inherit', fontSize: 'inherit', textDecoration: 'none' }}
                  >
                    {p.title}
                  </button>
                </h3>
                {p.lead_in && (
                  <div className="muted" style={{ fontSize: '.84rem', lineHeight: 1.4 }}>{p.lead_in}</div>
                )}
              </div>
              <div style={{ fontSize: '.84rem', fontWeight: 600, color: 'var(--cd-primary)' }} aria-hidden="true">Read Article →</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
