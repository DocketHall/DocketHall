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
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import ServiceIcon from '../../../core/ServiceIcon.jsx';
import { useReaderAccount } from './readerAccount.js';

export default function Toolbar({
  sidebarOpen,
  setSidebarOpen,
  cityTitle,
  chapterCount,
  totalNodeCount,
  q,
  setQ,
  standalone,
}) {
  const me = useReaderAccount();
  return (
    <div className="code-lib-topbar card">
      <div className="code-lib-topbar-left">
        <button
          type="button"
          className="btn sm"
          aria-expanded={sidebarOpen}
          aria-controls="code-lib-toc-sidebar"
          onClick={() => setSidebarOpen((v) => !v)}
        >
          {sidebarOpen ? 'Hide Contents' : 'Contents'}
        </button>
        <div className="u-display-flex u-items-center u-gap-55 u-minw-0">
          <ServiceIcon id="codification" size={18} badge />
          <div className="u-minw-0">
            <div className="u-m-0 u-fw-700 u-fs-100 u-white-space-nowrap u-overflow-hidden u-text-overflow-ellipsis">
              {cityTitle ? `${cityTitle} Code of Ordinances` : 'Municipal Code of Ordinances'}
            </div>
            <div className="muted u-fs-80">
              {chapterCount} Chapters · {totalNodeCount} Sections
            </div>
          </div>
        </div>
      </div>

      <div className="code-lib-topbar-right">
        <div className="code-lib-search-wrap">
          <input
            type="search"
            aria-label="Search City Code"
            placeholder="Search section #, keyword, or ordinance…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          {q.trim() && (
            <button type="button" className="btn sm" onClick={() => setQ('')}>
              Clear
            </button>
          )}
        </div>
        <a className="btn sm" href="/api/codification/public/full.pdf?download=1" target="_blank" rel="noreferrer">
          Full Code PDF
        <span className="sr-only"> (opens in new tab)</span></a>
        <button type="button" className="btn sm" onClick={() => window.print()}>
          Print
        </button>
        <RequestAccessibleVersionButton documentTitle="the full City Code" documentUrl="/code" sourceType="codification" me={me} />
        {!standalone && (
          <a className="btn sm primary" href="/code" target="_blank" rel="noreferrer">
            Full-Screen Reader
          <span className="sr-only"> (opens in new tab)</span></a>
        )}
      </div>
    </div>
  );
}
