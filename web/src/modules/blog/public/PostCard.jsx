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

export default function PostCard({ p, canEdit, onEdit, onRead }) {
  return (
    <div className="card u-margin-bottom-0 u-display-flex u-flex-direction-column u-justify-content-space-between">
      <div>
        {p.has_image && (
          <img
            src={`${p.image_url}?v=${p.updated_at || ''}`}
            alt={p.image_alt || ''}
            aria-hidden={p.image_alt ? undefined : 'true'}
            className="u-width-100pct u-height-180px u-object-fit-cover u-border-radius-6px u-margin-bottom-0p75rem"
          />
        )}
        <div className="u-display-flex u-gap-0p4rem u-flex-wrap-wrap u-align-items-center u-margin-bottom-0p4rem">
          <span className="badge neutral">{p.category_name}</span>
          {p.is_featured && (
            <span className="badge neutral">Featured</span>
          )}
          {p.computed_status !== 'published' && (
            <span className="badge disabled">{p.computed_status}</span>
          )}
          <span className="muted u-font-size-0p82rem">{formatDate(p.publish_at)}</span>
        </div>
        <h2 className="u-margin-0-0-0p4rem u-font-size-1p15rem">{p.title}</h2>
        {p.lead_in && (
          <p className="muted u-margin-0-0-0p65rem u-font-size-0p92rem u-line-height-1p5">{p.lead_in}</p>
        )}
        {Array.isArray(p.tags) && p.tags.length > 0 && (
          <div className="u-display-flex u-gap-0p3rem u-flex-wrap-wrap u-margin-bottom-0p65rem">
            {p.tags.map((t) => (
              <span key={t} className="badge neutral u-font-size-0p74rem">#{t}</span>
            ))}
          </div>
        )}
      </div>

      <div className="between u-padding-top-0p55rem u-border-top-1px-solid-slate-200 u-gap-0p5rem">
        <span className="muted u-font-size-0p82rem">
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
