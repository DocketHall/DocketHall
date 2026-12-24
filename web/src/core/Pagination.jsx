/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useEffect, useMemo, useState } from 'react';
import BusyButton from './BusyButton.jsx';
import { announce } from './announce.js';

/**
 * Client-side pagination state helper.
 * Automatically clamps the current page when filtered `items` shrinks.
 */
export function usePagination(items, defaultPageSize = 25) {
  const list = useMemo(() => (Array.isArray(items) ? items : []), [items]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(defaultPageSize);

  const totalItems = list.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safePage = Math.min(page, totalPages);

  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages);
    }
  }, [page, totalPages]);

  const pageItems = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return list.slice(start, start + pageSize);
  }, [list, pageSize, safePage]);

  const handlePageSizeChange = (nextSize) => {
    setPageSize(Number(nextSize) || defaultPageSize);
    setPage(1);
  };

  return {
    page: safePage,
    setPage,
    pageSize,
    setPageSize: handlePageSizeChange,
    totalItems,
    totalPages,
    pageItems,
  };
}

/**
 * Standard accessible Prev / Next pagination bar with range summary and page-size selector.
 *
 * `more` is for a list the server cuts off, such as one from usePagedList: Next on the last
 * page then loads more and goes on to it, so the list needs no "Load more" button as well.
 * `more.total` is how many the server has, when it says.
 *
 * @param {{ page: number, totalPages: number, totalItems: number, pageSize: number,
 *   onPageChange: (page: number) => void, onPageSizeChange?: (size: number) => void, pageSizeOptions?: number[],
 *   more?: { hasMore: boolean, loading: boolean, loadMore: () => unknown, error?: string, total?: number } }} props
 */
export default function Pagination({
  page,
  totalPages,
  totalItems,
  pageSize,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 25, 50, 100],
  more = undefined,
}) {
  const hasMore = Boolean(more?.hasMore);
  // Next was pressed on the last page: go on once the answer is here.
  const [waiting, setWaiting] = useState(false);
  // The bar stays once Next has loaded the rest, so that the button does not vanish under the focus.
  const [askedForMore, setAskedForMore] = useState(false);
  const loadingMore = Boolean(more?.loading);
  const failed = Boolean(more?.error);
  useEffect(() => {
    if (!waiting || loadingMore) return;
    setWaiting(false);
    if (failed) return;
    if (page < totalPages) {
      onPageChange(page + 1);
      announce(`Page ${page + 1} of ${totalPages}${hasMore ? ' or more' : ''}`);
    } else {
      announce(hasMore ? 'Nothing more was found. Press Next to keep looking.' : `End of the list. ${totalItems} in all.`);
    }
  }, [waiting, loadingMore, failed, hasMore, page, totalPages, totalItems, onPageChange]);

  if (!hasMore && !askedForMore && (!totalItems || totalItems <= Math.min(...pageSizeOptions))) {
    return null;
  }

  const goTo = (next) => {
    onPageChange(next);
    announce(`Page ${next} of ${totalPages}${hasMore ? ' or more' : ''}`);
  };
  const plus = hasMore ? '+' : '';
  const safePage = Math.min(Math.max(1, page), Math.max(1, totalPages));
  const start = Math.min(totalItems, (safePage - 1) * pageSize + 1);
  const end = Math.min(totalItems, safePage * pageSize);

  return (
    <div
      className="between"
      style={{
        marginTop: '.75rem',
        paddingTop: '.6rem',
        borderTop: '1px solid var(--cd-slate-200)',
        flexWrap: 'wrap',
        gap: '.5rem',
        fontSize: '.85rem',
      }}
    >
      <span className="muted">
        Showing {start}–{end} of {hasMore && more?.total ? more.total : `${totalItems}${plus}`}
      </span>
      <div className="actions" style={{ alignItems: 'center', gap: '.45rem', flexWrap: 'wrap' }}>
        {onPageSizeChange && (
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', margin: 0, fontSize: '.82rem' }}>
            <span className="muted">Rows:</span>
            <select
              aria-label="Rows per page"
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              style={{ width: 'auto', padding: '.22rem .4rem', fontSize: '.82rem' }}
            >
              {pageSizeOptions.map((n) => (
                <option key={n} value={n}>{n}</option>
              ))}
            </select>
          </label>
        )}
        {(totalPages > 1 || hasMore || askedForMore) && (
          <>
            <BusyButton
              className="btn sm"
              unavailable={safePage <= 1}
              onClick={() => goTo(Math.max(1, safePage - 1))}
            >
              &laquo; Prev
            </BusyButton>
            <span className="muted" style={{ minWidth: '5.5rem', textAlign: 'center' }}>
              Page {safePage} of {totalPages}{plus}
            </span>
            <BusyButton
              className="btn sm"
              busy={waiting}
              unavailable={safePage >= totalPages && !hasMore}
              onClick={() => {
                if (safePage < totalPages) goTo(safePage + 1);
                else { setWaiting(true); setAskedForMore(true); more?.loadMore(); }
              }}
            >
              {waiting ? 'Loading…' : <>Next &raquo;</>}
            </BusyButton>
          </>
        )}
      </div>
    </div>
  );
}
