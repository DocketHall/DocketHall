/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useEffect, useMemo, useState } from 'react';
import BusyButton from './BusyButton.jsx';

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
 */
export default function Pagination({
  page,
  totalPages,
  totalItems,
  pageSize,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 25, 50, 100],
}) {
  if (!totalItems || totalItems <= Math.min(...pageSizeOptions)) {
    return null;
  }

  const safePage = Math.min(Math.max(1, page), Math.max(1, totalPages));
  const start = (safePage - 1) * pageSize + 1;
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
        Showing {start}–{end} of {totalItems}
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
        {totalPages > 1 && (
          <>
            <BusyButton
              className="btn sm"
              unavailable={safePage <= 1}
              onClick={() => onPageChange(Math.max(1, safePage - 1))}
            >
              &laquo; Prev
            </BusyButton>
            <span className="muted" style={{ minWidth: '5.5rem', textAlign: 'center' }}>
              Page {safePage} of {totalPages}
            </span>
            <BusyButton
              className="btn sm"
              unavailable={safePage >= totalPages}
              onClick={() => onPageChange(Math.min(totalPages, safePage + 1))}
            >
              Next &raquo;
            </BusyButton>
          </>
        )}
      </div>
    </div>
  );
}
