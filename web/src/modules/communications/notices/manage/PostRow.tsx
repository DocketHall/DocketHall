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

import { confirmAction } from '../../../../core/ConfirmDialog.jsx';
import { api, formatDate, formatDateOnly } from '../../../../core/api.js';
import { announce } from '../../../../core/announce.js';
import { holdFocus } from '../../../../core/holdFocus.js';
import RowActions from '../../../../core/RowActions.jsx';
import FileCheckNote from '../../../../core/FileCheckNote.jsx';
import { isOfficeFile } from '../../../../core/fileProblems.js';
import { confirmEmailing } from '../../confirmEmailing.js';
import { CATEGORY_LABELS } from './constants.js';
import type { Notice } from '../../types.js';

interface PostRowProps {
  n: Notice;
  startEdit: (notice: Notice) => void;
  openResponses: (notice: Notice) => void;
  loadItems: () => unknown;
}

export default function PostRow({ n, startEdit, openResponses, loadItems }: PostRowProps) {
  return (
    <tr key={n.id}>
      <td>
        <strong>{n.title}</strong>
        {n.is_pinned && <span className="badge gap-left tone-warn">Pinned</span>}
        {n.summary && <div className="muted small-text">{n.summary}</div>}
        {/* The address changes when the post does, so a replaced file of the same name is checked again. */}
        {n.attachment_url === `/api/notices/public/${n.id}/attachment` && isOfficeFile(n.attachment_filename) && (
          <FileCheckNote url={`/api/notices/${n.id}/attachment/accessibility?v=${encodeURIComponent(n.updated_at || '')}`} name={n.attachment_filename!} />
        )}
      </td>
      <td><span className="badge neutral">{CATEGORY_LABELS[n.category] || n.category}</span></td>
      <td className="muted small-text">
        {n.deadline_at ? `Due: ${formatDateOnly(n.deadline_at)}` : '—'}
        {n.expires_at ? ` · Hides: ${formatDateOnly(n.expires_at)}` : ''}
        <div>Posted {formatDate(n.publish_at)}</div>
      </td>
      <td>
        <span className={`badge ${n.is_published && !n.past_hide_date ? 'active' : 'disabled'}`}>
          {!n.is_published ? 'Draft' : n.past_hide_date ? 'Past Hide Date' : 'Published'}
        </span>
      </td>
      <td>
        <RowActions label={`More actions for notice ${n.title}`} focusGroup="notice-delete">
          <button type="button" className="btn sm" aria-label={`Edit notice ${n.title}`} data-focus-key={`notice-edit-${n.id}`} onClick={() => startEdit(n)}>Edit</button>
          {(n.category === 'job' || n.category === 'bid') && (
            <button
              type="button"
              className="btn sm"
              aria-label={`Responses for ${n.title}`}
              data-focus-key={`notice-responses-${n.id}`}
              onClick={() => openResponses(n)}
            >
              Responses
            </button>
          )}
          <button
            type="button"
            className="btn sm"
            aria-label={`${n.is_published ? 'Unpublish' : 'Publish'} notice ${n.title}`}
            data-focus-key={`notice-publish-${n.id}`}
            onClick={async (e) => {
              const restore = holdFocus(e.currentTarget);
              const confirmed = !n.is_published && n.notify_subscribers ? await confirmEmailing('notices') : 0;
              if (confirmed === null) return;
              if (n.is_published && !(await confirmAction({
                title: `Unpublish "${n.title}"?`,
                message: 'Residents can no longer see it until you publish it again.',
                confirmLabel: 'Unpublish',
              }))) return;
              await api(`/api/notices/${n.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ is_published: !n.is_published, ...(confirmed && { confirmed_recipients: confirmed }) }),
              });
              await loadItems();
              announce(`${n.title} ${n.is_published ? 'unpublished' : 'published'}`);
              restore();
            }}
          >
            {n.is_published ? 'Unpublish' : 'Publish'}
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete notice ${n.title}`}
            data-focus-group="notice-delete"
            onClick={async (e) => {
              const restore = holdFocus(e.currentTarget);
              if (!(await confirmAction(`Delete "${n.title}"?`))) return;
              await api(`/api/notices/${n.id}`, { method: 'DELETE' });
              await loadItems();
              announce(`Deleted ${n.title}`);
              restore();
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
  );
}
