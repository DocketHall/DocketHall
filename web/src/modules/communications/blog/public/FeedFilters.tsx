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

import React, { type Dispatch, type SetStateAction } from 'react';
import FilterChips from '../../../../core/FilterChips.jsx';
import type { BlogCategory } from '../types.js';

export interface FeedFiltersProps {
  categories: BlogCategory[];
  tags: string[];
  selectedCat: string;
  setSelectedCat: (slug: string) => void;
  selectedTag: string;
  setSelectedTag: Dispatch<SetStateAction<string>>;
  selectPostSlug: (slug: string) => void;
}

export default function FeedFilters({
  categories,
  tags,
  selectedCat,
  setSelectedCat,
  selectedTag,
  setSelectedTag,
  selectPostSlug,
}: FeedFiltersProps) {
  return (
    <>
      <FilterChips
        label="Filter posts by category"
        choices={[{ id: '', label: 'All Categories' }, ...categories.map((c) => ({ id: c.slug, label: c.name, count: c.published_count }))]}
        value={selectedCat}
        onChange={(slug) => { setSelectedCat(slug); selectPostSlug(''); }}
      />

      {tags.length > 0 && (
        <div className="cluster-center gap-above-sm">
          <span className="muted small-text">Tags:</span>
          {selectedTag && (
            <button
              type="button"
              className="btn sm"
              onClick={() => setSelectedTag('')}
            >
              Clear Tag ({selectedTag}) <span aria-hidden="true">×</span>
            </button>
          )}
          <FilterChips
            label="Filter posts by tag"
            className="cluster-center"
            choices={tags.map((t) => ({ id: t.toLowerCase(), label: `#${t}` }))}
            value={selectedTag.toLowerCase()}
            onChange={(tag) => { setSelectedTag((prev) => (prev.toLowerCase() === tag ? '' : tag)); selectPostSlug(''); }}
          />
        </div>
      )}
    </>
  );
}
