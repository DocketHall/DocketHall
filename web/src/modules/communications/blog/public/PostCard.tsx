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
import StatusBadge from '../../../../core/StatusBadge.jsx';
import Tag from '../../../../core/Tag.jsx';
import { formatDate } from '../../../../core/api.js';
import type { ReadPost } from '../types.js';
import { counted } from '../../../../core/words.js';

interface PostCardProps {
  p: ReadPost;
  canEdit: boolean;
  onEdit: (post: ReadPost) => void;
  onRead: (slug: string) => void;
}

export default function PostCard({ p, canEdit, onEdit, onRead }: PostCardProps) {
  return (
    <div className="card stack flush-bottom">
      <div className="grow">
        {p.has_image && (
          <img
            src={`${p.image_url}?v=${p.updated_at || ''}`}
            alt={p.image_alt || ''}
            aria-hidden={p.image_alt ? undefined : 'true'}
            className="com-cover"
          />
        )}
        <div className="cluster-center gap-below-sm">
          <Tag>{p.category_name}</Tag>
          {p.is_featured && (
            <Tag>Featured</Tag>
          )}
          {p.computed_status !== 'published' && (
            <StatusBadge kind="post_state" status={p.computed_status} />
          )}
          <span className="muted small-text">{formatDate(p.publish_at)}</span>
        </div>
        <h2 className="panel-title">{p.title}</h2>
        {p.lead_in && (
          <p className="muted muted-small gap-below-sm flush-top">{p.lead_in}</p>
        )}
        {Array.isArray(p.tags) && p.tags.length > 0 && (
          <div className="cluster gap-below">
            {p.tags.map((t) => (
              <Tag key={t} className="small-text">#{t}</Tag>
            ))}
          </div>
        )}
      </div>

      <div className="between divided">
        <span className="muted small-text">
          {p.effective_comment_policy === 'disabled'
            ? 'Comments disabled'
            : counted(p.approved_comment_count, 'comment')}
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
