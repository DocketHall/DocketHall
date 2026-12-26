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
import { confirmEmailing } from '../confirmEmailing.js';
import { POLICY_LABELS, STATUS_BADGE } from './blogFields.js';
import type { BlogPost } from './types.js';

interface BlogPostRowProps {
  p: BlogPost;
  startEditPost: (post: BlogPost) => void;
  closeDeletedPost: (id: number) => void;
  loadPosts: () => unknown;
  loadCategories: () => unknown;
}

export default function BlogPostRow({ p, startEditPost, closeDeletedPost, loadPosts, loadCategories }: BlogPostRowProps) {
  const st = STATUS_BADGE[p.computed_status] || STATUS_BADGE.draft;
  return (
    <tr>
      <td>
        <div className="icon-row">
          {p.has_image && (
            <img
              src={`${p.image_url}?v=${p.updated_at || ''}`}
              alt=""
              className="com-thumb"
            />
          )}
          <div>
            <strong>{p.title}</strong>
            {p.is_featured && (
              <span className="badge neutral gap-left">
                Featured
              </span>
            )}
            {p.lead_in && <div className="muted small-text">{p.lead_in}</div>}
            {Array.isArray(p.tags) && p.tags.length > 0 && (
              <div className="cluster gap-above-sm">
                {p.tags.map((t) => (
                  <span key={t} className="badge neutral small-text">{t}</span>
                ))}
              </div>
            )}
          </div>
        </div>
      </td>
      <td><span className="badge neutral">{p.category_name}</span></td>
      <td className="muted small-text">
        <div>Start: {formatDate(p.publish_at)}</div>
        {p.expires_at && <div>Stop: {formatDate(p.expires_at)}</div>}
        <div>RSS: {p.in_rss ? 'Yes' : 'No'}</div>
      </td>
      <td className="muted small-text">
        <div>{POLICY_LABELS[p.effective_comment_policy] || p.effective_comment_policy}</div>
        <div>
          {p.approved_comment_count} approved
          {p.pending_comment_count! > 0 ? ` · ${p.pending_comment_count} pending` : ''}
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
              const emails = !p.is_published && p.category_allow_subscriptions && p.category_is_public;
              if (emails && (await confirmEmailing('blog')) === null) return;
              if (p.is_published && !(await confirmAction({
                title: `Unpublish "${p.title}"?`,
                message: 'Residents can no longer see it until you publish it again.',
                confirmLabel: 'Unpublish',
              }))) return;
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
              closeDeletedPost(p.id);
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
