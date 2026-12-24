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
import LoadError from '../../../core/LoadError.jsx';
import { usePageTitle } from '../../../core/pageTitle.js';
import { LoadMore } from '../../../core/LoadMore.jsx';
import NoticeCard from './public/NoticeCard.jsx';
import { useNoticeList } from './public/useNoticeList.js';
import { useNoticeResponse } from './public/useNoticeResponse.js';

export default function NoticesPublicTab({ me = null, features = /** @type {Record<string, boolean>} */ ({}), initialItemId = '', onItemChange }) {
  const [cat, setCat] = useState('');
  const [q, setQ] = useState('');
  const [expandedId, setExpandedId] = useState(() => (initialItemId ? Number(initialItemId) || null : null));
  const response = useNoticeResponse(me);
  const { list, items, companionIds, updatingIds, archivedIds } = useNoticeList({ cat, q });
  usePageTitle(items.find((n) => n.id === expandedId)?.title);

  useEffect(() => {
    setExpandedId(initialItemId ? (Number(initialItemId) || null) : null);
  }, [initialItemId]);

  function toggle(nextId) {
    setExpandedId(nextId);
    onItemChange?.(nextId ? String(nextId) : '');
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <p className="muted" style={{ margin: 0 }}>
            Read city news flashes, public hearing notices{features.bids !== false ? ', open RFPs/bids' : ''}{features.jobs !== false ? ', and job postings' : ''}.
          </p>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            <select aria-label="Filter notices by category" value={cat} onChange={(e) => setCat(e.target.value)} style={{ width: 'auto' }}>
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
              style={{ width: 'min(100%, 240px)' }}
            />
          </div>
        </div>

        {list.error && <LoadError message={list.error} onRetry={list.reload} />}
        {list.loading && !items.length ? (
          <LoadingSkeleton variant="table" label="Loading notices…" />
        ) : items.length === 0 ? !list.error && (
          <EmptyState>No active notices, news, bids, or job postings right now.</EmptyState>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.75rem' }}>
            {items.map((n) => (
              <NoticeCard
                key={n.id}
                n={n}
                isOpen={expandedId === n.id}
                onToggle={toggle}
                companionIds={companionIds}
                updatingIds={updatingIds}
                isArchived={archivedIds.has(n.id)}
                response={response}
              />
            ))}
          </div>
        )}
        <LoadMore list={list} noun="notices" />
      </div>
    </div>
  );
}
