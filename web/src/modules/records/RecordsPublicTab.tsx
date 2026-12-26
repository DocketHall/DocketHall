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

import React, { useEffect, useRef, useState } from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import LoadError from '../../core/LoadError.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { useResultAnnouncement, countFound } from '../../public/useResultAnnouncement.js';
import RecordFilters from './public/RecordFilters.jsx';
import FoiaPanel from './public/FoiaPanel.jsx';
import RecordCard from './public/RecordCard.jsx';
import { useFoiaRequest } from './public/useFoiaRequest.js';
import { useRecordList } from './public/useRecordList.js';
import type { UserPayload } from '../../core/types.js';
import type { RepositoryRecord } from './types.js';

interface RecordsPublicTabProps {
  me?: UserPayload | null;
  features?: Record<string, boolean>;
  /** From an emailed link: a request number to check, or a record number to show. */
  initialItemId?: string;
  /** What the city calls the law on public records, if it has said. */
  lawName?: string;
}

export default function RecordsPublicTab({ me = null, features = {}, initialItemId = '', lawName = '' }: RecordsPublicTabProps) {
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const [year, setYear] = useState('');
  const [showFoia, setShowFoia] = useState(false);
  const foia = useFoiaRequest(me);
  const { updatingIds, list, items, categoryOptions, yearOptions } = useRecordList({ q, category, year });
  const pg = usePagination(items, 25);
  const openRequest = foia.openRequest;
  // Once for each link: openRequest is new on every render.
  const opened = useRef('');
  useEffect(() => {
    if (!initialItemId || opened.current === initialItemId) return;
    opened.current = initialItemId;
    if (/^PRR-/i.test(initialItemId)) {
      setShowFoia(true);
      openRequest(initialItemId);
    } else {
      setQ(initialItemId);
    }
  }, [initialItemId, openRequest]);
  useResultAnnouncement(`${q}|${category}|${year}`, list.loading ? null : countFound(items.length, 'record'));

  return (
    <div className="card">
      <RecordFilters
        q={q}
        setQ={setQ}
        category={category}
        setCategory={setCategory}
        year={year}
        setYear={setYear}
        categoryOptions={categoryOptions}
        yearOptions={yearOptions}
        features={features}
        showFoia={showFoia}
        setShowFoia={setShowFoia}
      />

      {features.foia_requests !== false && showFoia && <FoiaPanel me={me} foia={foia} lawName={lawName} />}

      {list.error && <LoadError message={list.error} onRetry={list.reload} />}
      {list.loading && !items.length ? (
        <LoadingSkeleton variant="table" label="Loading public records…" />
      ) : !items.length ? !list.error && (
        <EmptyState role="status">No public repository documents match your search.</EmptyState>
      ) : (
        <div className="card-grid-auto" role="region" aria-label="Public contracts, resolutions, and records">
          {pg.pageItems.map((r: RepositoryRecord) => <RecordCard key={r.id} me={me} r={r} updatingIds={updatingIds} />)}
        </div>
      )}
      <Pagination
        page={pg.page}
        totalPages={pg.totalPages}
        totalItems={pg.totalItems}
        pageSize={pg.pageSize}
        onPageChange={pg.setPage}
        onPageSizeChange={pg.setPageSize}
        more={list}
      />
    </div>
  );
}
