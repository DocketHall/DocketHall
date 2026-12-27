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
import SearchForm from '../../../core/SearchForm.jsx';
import ServiceIcon from '../../../core/ServiceIcon.jsx';
import { useReaderAccount } from './readerAccount.js';
import type { Dispatch, SetStateAction } from 'react';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

interface ToolbarProps {
  sidebarOpen: boolean;
  setSidebarOpen: Dispatch<SetStateAction<boolean>>;
  cityTitle: string;
  chapterCount: number;
  totalNodeCount: number;
  q: string;
  setQ: (q: string) => void;
  standalone: boolean;
}

export default function Toolbar({
  sidebarOpen,
  setSidebarOpen,
  cityTitle,
  chapterCount,
  totalNodeCount,
  q,
  setQ,
  standalone,
}: ToolbarProps) {
  const me = useReaderAccount();
  return (
    <div className="card flush cluster-between code-lib-no-print">
      <div className="media-row">
        <button
          type="button"
          className="btn sm"
          aria-expanded={sidebarOpen}
          aria-controls="code-lib-toc-sidebar"
          onClick={() => setSidebarOpen((v) => !v)}
        >
          {sidebarOpen ? 'Hide Contents' : 'Contents'}
        </button>
        <div className="media-row">
          <ServiceIcon id="codification" size={18} badge />
          <div className="shrinkable">
            <div className="strong">
              {cityTitle ? `${cityTitle} Code of Ordinances` : 'Municipal Code of Ordinances'}
            </div>
            <div className="muted small-text">
              {chapterCount} Chapters · {totalNodeCount} Sections
            </div>
          </div>
        </div>
      </div>

      <div className="cluster-center">
        <SearchForm label="City Code" resultsId="code-lib-reader-top" className="cluster-center field-lg">
          <input
            maxLength={SEARCH_LENGTH}
            type="search"
            aria-label="Search City Code"
            placeholder="Search section #, keyword, or ordinance…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </SearchForm>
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
