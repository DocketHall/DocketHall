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

export default function LiveEditBar({ liveEdit, setLiveEdit, onNewPost }) {
  return (
    <div
      className="card u-padding-0p75rem-1rem u-margin-bottom-0"
      style={{ background: liveEdit ? 'var(--c-orange-50)' : 'var(--c-slate-50)', borderColor: liveEdit ? 'var(--c-orange-400)' : 'var(--c-slate-300)' }}
    >
      <div className="between u-gap-0p65rem">
        <div className="u-display-flex u-align-items-center u-gap-0p65rem u-flex-wrap-wrap">
          <button
            type="button"
            aria-pressed={liveEdit}
            className={`btn sm${liveEdit ? ' primary' : ''}`}
            onClick={() => setLiveEdit((v) => !v)}
          >
            {liveEdit ? 'Live Edit: ON' : 'Live Edit: OFF'}
          </button>
          <span className="muted u-font-size-0p85rem">
            {liveEdit
              ? 'Live Edit active — create posts, edit custom category headers, and publish directly on this page.'
              : 'Turn on Live Edit to add posts or customize page text right from this view.'}
          </span>
        </div>
        <div className="actions">
          {liveEdit && (
            <button type="button" className="btn sm primary" onClick={onNewPost}>
              + New Blog Post
            </button>
          )}
          <a href="/app/blog-manage" className="btn sm">Blog Workspace <span aria-hidden="true">→</span></a>
        </div>
      </div>
    </div>
  );
}
