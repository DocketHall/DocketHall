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

import { handleTabListKeyDown } from '../../../core/a11y.js';
import Tag from '../../../core/Tag.jsx';
import type { SetTab } from './types.js';

/** Page title, feed links and the section tabs. */
interface BlogManageHeaderProps {
  tab: string;
  setTab: SetTab;
  postCount: number;
  categoryCount: number;
  pendingCount: number;
}

export default function BlogManageHeader({ tab, setTab, postCount, categoryCount, pendingCount }: BlogManageHeaderProps) {
  return (
    <>
      <div className="between gap-below">
        <h1 className="flush">Blog &amp; Articles</h1>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS Feed XML<span className="sr-only"> (opens in new tab)</span></a>
          <a href="/blog" target="_blank" rel="noreferrer" className="btn sm">View Public Blog<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="News and updates sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'posts'} tabIndex={tab === 'posts' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'posts' ? ' active' : ''}`}
          onClick={() => setTab('posts')}
        >
          Blog Posts ({postCount})
        </button>
        <button role="tab" aria-selected={tab === 'categories'} tabIndex={tab === 'categories' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'categories' ? ' active' : ''}`}
          onClick={() => setTab('categories')}
        >
          Categories &amp; Custom Headers ({categoryCount})
        </button>
        <button role="tab" aria-selected={tab === 'comments'} tabIndex={tab === 'comments' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'comments' ? ' active' : ''}`}
          onClick={() => setTab('comments')}
        >
          <span>Comment Moderation</span>
          {pendingCount > 0 && (
            <Tag tone="warn">{pendingCount}</Tag>
          )}
        </button>
        <button role="tab" aria-selected={tab === 'settings'} tabIndex={tab === 'settings' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'settings' ? ' active' : ''}`}
          onClick={() => setTab('settings')}
        >
          Blog Settings &amp; Feed
        </button>
      </div>
    </>
  );
}
