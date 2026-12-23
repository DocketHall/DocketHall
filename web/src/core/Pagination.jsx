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
      className="between u-margin-top-0p75rem u-padding-top-0p6rem u-border-top-1px-solid-slate-200 u-flex-wrap-wrap u-gap-0p5rem u-font-size-0p85rem"
    >
      <span className="muted">
        Showing {start}–{end} of {totalItems}
      </span>
      <div className="actions u-align-items-center u-gap-0p45rem u-flex-wrap-wrap">
        {onPageSizeChange && (
          <label className="u-display-inline-flex u-align-items-center u-gap-0p35rem u-margin-0 u-font-size-0p82rem">
            <span className="muted">Rows:</span>
            <select
              aria-label="Rows per page"
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              className="u-width-auto u-padding-0p22rem-0p4rem u-font-size-0p82rem"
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
            <span className="muted u-min-width-5p5rem u-text-align-center">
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
