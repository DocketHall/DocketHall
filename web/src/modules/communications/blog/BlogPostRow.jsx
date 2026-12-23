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

import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api, formatDate } from '../../../core/api.js';
import RowActions from '../../../core/RowActions.jsx';
import { POLICY_LABELS, STATUS_BADGE } from './blogFields.js';

export default function BlogPostRow({ p, startEditPost, loadPosts, loadCategories }) {
  const st = STATUS_BADGE[p.computed_status] || STATUS_BADGE.draft;
  return (
    <tr>
      <td>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem' }}>
          {p.has_image && (
            <img
              src={`${p.image_url}?v=${p.updated_at || ''}`}
              alt=""
              style={{ width: 46, height: 36, objectFit: 'cover', borderRadius: 4, flexShrink: 0 }}
            />
          )}
          <div>
            <strong>{p.title}</strong>
            {p.is_featured && (
              <span className="badge neutral" style={{ marginLeft: '.35rem' }}>
                Featured
              </span>
            )}
            {p.lead_in && <div className="muted" style={{ fontSize: '.81rem' }}>{p.lead_in}</div>}
            {Array.isArray(p.tags) && p.tags.length > 0 && (
              <div style={{ display: 'flex', gap: '.25rem', flexWrap: 'wrap', marginTop: '.2rem' }}>
                {p.tags.map((t) => (
                  <span key={t} className="badge neutral" style={{ fontSize: '.72rem' }}>{t}</span>
                ))}
              </div>
            )}
          </div>
        </div>
      </td>
      <td><span className="badge neutral">{p.category_name}</span></td>
      <td className="muted" style={{ fontSize: '.82rem' }}>
        <div>Start: {formatDate(p.publish_at)}</div>
        {p.expires_at && <div>Stop: {formatDate(p.expires_at)}</div>}
        <div>RSS: {p.in_rss ? 'Yes' : 'No'}</div>
      </td>
      <td className="muted" style={{ fontSize: '.82rem' }}>
        <div>{POLICY_LABELS[p.effective_comment_policy] || p.effective_comment_policy}</div>
        <div>
          {p.approved_comment_count} approved
          {p.pending_comment_count > 0 ? ` · ${p.pending_comment_count} pending` : ''}
        </div>
      </td>
      <td>
        <span className={`badge ${st.cls || ''}`} style={st.style}>
          {st.label}
        </span>
      </td>
      <td>
        <RowActions label={`More actions for post ${p.title}`}>
          <button type="button" className="btn sm" aria-label={`Edit post ${p.title}`} onClick={() => startEditPost(p)}>Edit</button>
          <button
            type="button"
            className="btn sm"
            aria-label={`${p.is_published ? 'Unpublish' : 'Publish'} post ${p.title}`}
            onClick={async () => {
              await api(`/api/blog/posts/${p.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ is_published: !p.is_published }),
              });
              await Promise.all([loadPosts(), loadCategories()]);
            }}
          >
            {p.is_published ? 'Unpublish' : 'Publish'}
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete post ${p.title}`}
            onClick={async () => {
              if (!(await confirmAction(`Delete post "${p.title}"?`))) return;
              await api(`/api/blog/posts/${p.id}`, { method: 'DELETE' });
              await Promise.all([loadPosts(), loadCategories()]);
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
  );
}
