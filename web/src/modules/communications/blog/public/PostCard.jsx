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

export default function PostCard({ p, canEdit, onEdit, onRead }) {
  return (
    <div className="card" style={{ marginBottom: 0, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
      <div>
        {p.has_image && (
          <img
            src={`${p.image_url}?v=${p.updated_at || ''}`}
            alt={p.image_alt || ''}
            aria-hidden={p.image_alt ? undefined : 'true'}
            style={{ width: '100%', height: 180, objectFit: 'cover', borderRadius: 6, marginBottom: '.75rem' }}
          />
        )}
        <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center', marginBottom: '.4rem' }}>
          <span className="badge neutral">{p.category_name}</span>
          {p.is_featured && (
            <span className="badge neutral">Featured</span>
          )}
          {p.computed_status !== 'published' && (
            <span className="badge disabled">{p.computed_status}</span>
          )}
          <span className="muted" style={{ fontSize: '.82rem' }}>{formatDate(p.publish_at)}</span>
        </div>
        <h2 style={{ margin: '0 0 .4rem', fontSize: '1.15rem' }}>{p.title}</h2>
        {p.lead_in && (
          <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.92rem', lineHeight: 1.5 }}>{p.lead_in}</p>
        )}
        {Array.isArray(p.tags) && p.tags.length > 0 && (
          <div style={{ display: 'flex', gap: '.3rem', flexWrap: 'wrap', marginBottom: '.65rem' }}>
            {p.tags.map((t) => (
              <span key={t} className="badge neutral" style={{ fontSize: '.74rem' }}>#{t}</span>
            ))}
          </div>
        )}
      </div>

      <div className="between" style={{ paddingTop: '.55rem', borderTop: '1px solid var(--cd-slate-200)', gap: '.5rem' }}>
        <span className="muted" style={{ fontSize: '.82rem' }}>
          {p.effective_comment_policy === 'disabled'
            ? 'Comments disabled'
            : `${p.approved_comment_count} comment${p.approved_comment_count === 1 ? '' : 's'}`}
        </span>
        <div className="actions">
          {canEdit && (
            <button type="button" className="btn sm" aria-label={`Edit: ${p.title}`} onClick={() => onEdit(p)}>
              Edit
            </button>
          )}
          <button
            type="button"
            className="btn sm primary"
            aria-label={`Read Full Post: ${p.title}`}
            onClick={() => onRead(p.slug)}
          >
            Read Full Post <span aria-hidden="true">→</span>
          </button>
        </div>
      </div>
    </div>
  );
}
