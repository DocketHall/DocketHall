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

/* Search box, severity chips and category chips on the Action Items page. */

import React from 'react';
import { CATEGORY_LABELS } from './actionItemsUtils.js';

export default function ActionItemsFilters({
  total,
  urgentCount,
  categories,
  categoryCounts,
  search,
  onSearch,
  severityFilter,
  onSeverityFilter,
  categoryFilter,
  onCategoryFilter,
  searchRef,
}) {
  return (
    <div
      className="stack surface box-pad gap-below"
    >
      <div className="between gap-lg">
        <input
          ref={searchRef}
          type="search"
          aria-label="Filter action items"
          placeholder="Search action items…"
          value={search}
          onChange={(e) => onSearch(e.target.value)}
          className="field-lg"
        />
        <div className="actions">
          {[
            { id: 'all', label: 'All Severities' },
            { id: 'urgent', label: `Urgent (${urgentCount})` },
            { id: 'normal', label: `Standard (${total - urgentCount})` },
          ].map((opt) => (
            <button
              key={opt.id}
              type="button"
              className={`category-chip${severityFilter === opt.id ? ' active' : ''}`} aria-pressed={severityFilter === opt.id}
              onClick={() => onSeverityFilter(opt.id)}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {categories.length > 1 && (
        <div className="actions">
          <button
            type="button"
            className={`category-chip${categoryFilter === 'all' ? ' active' : ''}`} aria-pressed={categoryFilter === 'all'}
            onClick={() => onCategoryFilter('all')}
          >
            All Categories ({total})
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`category-chip${categoryFilter === cat ? ' active' : ''}`} aria-pressed={categoryFilter === cat}
              onClick={() => onCategoryFilter(cat)}
            >
              {CATEGORY_LABELS[cat] || cat} ({categoryCounts[cat]})
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
