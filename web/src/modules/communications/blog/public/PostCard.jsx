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
    <div className="card u-mb-0 u-display-flex u-dir-column u-justify-space-between">
      <div>
        {p.has_image && (
          <img
            src={`${p.image_url}?v=${p.updated_at || ''}`}
            alt={p.image_alt || ''}
            aria-hidden={p.image_alt ? undefined : 'true'}
            className="u-w-full u-h-180px u-object-fit-cover u-radius-6px u-mb-75"
          />
        )}
        <div className="u-display-flex u-gap-40 u-wrap-wrap u-items-center u-mb-40">
          <span className="badge neutral">{p.category_name}</span>
          {p.is_featured && (
            <span className="badge neutral">Featured</span>
          )}
          {p.computed_status !== 'published' && (
            <span className="badge disabled">{p.computed_status}</span>
          )}
          <span className="muted u-fs-80">{formatDate(p.publish_at)}</span>
        </div>
        <h2 className="u-m-0-0-p4rem u-fs-110">{p.title}</h2>
        {p.lead_in && (
          <p className="muted u-m-0-0-p65rem u-fs-90 u-leading-1p5">{p.lead_in}</p>
        )}
        {Array.isArray(p.tags) && p.tags.length > 0 && (
          <div className="u-display-flex u-gap-30 u-wrap-wrap u-mb-65">
            {p.tags.map((t) => (
              <span key={t} className="badge neutral u-fs-75">#{t}</span>
            ))}
          </div>
        )}
      </div>

      <div className="between u-pt-55 u-border-top-1px-solid-slate-200 u-gap-50">
        <span className="muted u-fs-80">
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
