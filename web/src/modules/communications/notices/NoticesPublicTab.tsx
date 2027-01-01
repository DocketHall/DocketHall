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
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import NotFoundNote from '../../../core/NotFoundNote.jsx';
import LoadError from '../../../core/LoadError.jsx';
import { usePageTitle } from '../../../core/pageTitle.js';
import { LoadMore } from '../../../core/LoadMore.jsx';
import NoticeCard from './public/NoticeCard.jsx';
import { useNoticeList } from './public/useNoticeList.js';
import { useNoticeResponse } from './public/useNoticeResponse.js';
import type { UserPayload } from '../../../core/types.js';
import type { Notice } from '../types.js';

interface NoticesPublicTabProps {
  me?: UserPayload | null;
  features?: Record<string, boolean>;
  initialItemId?: string;
  onItemChange?: (id: string) => void;
}

/** Whether the city has no notice with this id. Loads the rest of the list to find out. */
function useMissingNotice(list: ReturnType<typeof useNoticeList>['list'], id: string, filter: string) {
  const { items, loading, error, hasMore, loadMore } = list;
  const unseen = id !== '' && !filter && !loading && !error && !items.some((n: Notice) => String(n.id) === id);
  useEffect(() => { if (unseen && hasMore) void loadMore(); }, [unseen, hasMore, loadMore]);
  return unseen && !hasMore;
}

export default function NoticesPublicTab({ me = null, features = {}, initialItemId = '', onItemChange }: NoticesPublicTabProps) {
  const [cat, setCat] = useState('');
  const [q, setQ] = useState('');
  const [expandedId, setExpandedId] = useState<number | null>(() => (initialItemId ? Number(initialItemId) || null : null));
  const response = useNoticeResponse(me);
  const { list, items, companionIds, webOnlyIds, updatingIds, archivedEntries } = useNoticeList({ cat, q });
  usePageTitle(items.find((n: Notice) => n.id === expandedId)?.title);

  useEffect(() => {
    setExpandedId(initialItemId ? (Number(initialItemId) || null) : null);
  }, [initialItemId]);

  const filter = q.trim() + cat;
  const missing = useMissingNotice(list, initialItemId, filter);

  function toggle(nextId: number | null) {
    setExpandedId(nextId);
    onItemChange?.(nextId ? String(nextId) : '');
  }

  return (
    <div className="stack-lg">
      <div className="card">
        <div className="between wraps-head">
          <p className="muted flush">
            Read city news flashes, public hearing notices{features.bids !== false ? ', open RFPs/bids' : ''}{features.jobs !== false ? ', and job postings' : ''}.
          </p>
          <div className="cluster">
            <select aria-label="Filter notices by category" value={cat} onChange={(e) => setCat(e.target.value)} className="keep-size">
              <option value="">All Categories</option>
              <option value="news">City News</option>
              <option value="public_notice">Public Notices</option>
              {features.bids !== false && <option value="bid">Bids &amp; RFPs</option>}
              {features.jobs !== false && <option value="job">Job Openings</option>}
            </select>
            <input
              aria-label={features.bids !== false && features.jobs !== false ? 'Search notices, bids, and jobs' : 'Search notices'}
              placeholder={features.bids !== false && features.jobs !== false ? 'Search notices, bids, jobs…' : 'Search notices…'}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="min-lg"
            />
          </div>
        </div>

        {missing && <NotFoundNote what="notice" />}
        {list.error && <LoadError message={list.error} onRetry={list.reload} />}
        {list.loading && !items.length ? (
          <LoadingSkeleton variant="table" label="Loading notices…" />
        ) : items.length === 0 ? !list.error && (
          <EmptyState>{filter ? 'Nothing matches your search or category.' : 'No active notices, news, bids, or job postings right now.'}</EmptyState>
        ) : (
          <div className="stack">
            {items.map((n: Notice) => (
              <NoticeCard
                key={n.id}
                n={n}
                isOpen={expandedId === n.id}
                onToggle={toggle}
                companionIds={companionIds}
                webOnly={webOnlyIds.has(n.id)}
                updatingIds={updatingIds}
                archiveEntry={archivedEntries.get(n.id)}
                response={response}
                me={me}
              />
            ))}
          </div>
        )}
        <LoadMore list={list} noun="notices" />
      </div>
    </div>
  );
}
