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
import type { Dispatch, SetStateAction } from 'react';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

export default function RecordFilters({ q, setQ, category, setCategory, year, setYear, categoryOptions, yearOptions, features, showFoia, setShowFoia }: {
  q: string;
  setQ: (q: string) => void;
  category: string;
  setCategory: (category: string) => void;
  year: string;
  setYear: (year: string) => void;
  categoryOptions: string[];
  yearOptions: string[];
  features: Record<string, boolean>;
  showFoia: boolean;
  setShowFoia: Dispatch<SetStateAction<boolean>>;
}) {
  return (
    <div className="between gap-below">
      <p className="muted flush">Publicly published municipal contracts, resolutions, ordinances, and agreements.{' '}
        <a href="/api/pdf/public/archive?format=html">Document archive</a>
      </p>
      <div className="cluster full-basis">
        <input maxLength={SEARCH_LENGTH} aria-label="Search public records" placeholder="Search doc #, title, counterparty…" value={q} onChange={(e) => setQ(e.target.value)} className="field-md" />
        <select aria-label="Filter by Category" value={category} onChange={(e) => setCategory(e.target.value)} className="inline-select">
          <option value="">All Categories</option>
          {categoryOptions.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select aria-label="Filter by Year" value={year} onChange={(e) => setYear(e.target.value)} className="inline-select">
          <option value="">All Years</option>
          {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
        {features.foia_requests !== false && (
          <button type="button" className="btn sm" aria-expanded={showFoia} onClick={() => setShowFoia((v) => !v)}>
            {showFoia ? 'Hide Data Request' : '+ Request Public Record'}
          </button>
        )}
      </div>
    </div>
  );
}
