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
import type { BlogCategory } from '../types.js';

export interface FeedFiltersProps {
  categories: BlogCategory[];
  tags: string[];
  liveEdit: boolean;
  selectedCat: string;
  setSelectedCat: (slug: string) => void;
  selectedTag: string;
  setSelectedTag: Dispatch<SetStateAction<string>>;
  selectPostSlug: (slug: string) => void;
}

export default function FeedFilters({
  categories,
  tags,
  liveEdit,
  selectedCat,
  setSelectedCat,
  selectedTag,
  setSelectedTag,
  selectPostSlug,
}: FeedFiltersProps) {
  return (
    <>
      <div className="actions" role="group" aria-label="Filter posts by category">
        <button
          type="button"
          aria-pressed={selectedCat === ''}
          className={`category-chip${selectedCat === '' ? ' active' : ''}`}
          onClick={() => { setSelectedCat(''); selectPostSlug(''); }}
        >
          All Categories
        </button>
        {categories.map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={selectedCat === c.slug}
            className={`category-chip${selectedCat === c.slug ? ' active' : ''}`}
            onClick={() => { setSelectedCat(c.slug); selectPostSlug(''); }}
          >
            {c.name} ({liveEdit ? c.post_count : c.published_count})
          </button>
        ))}
      </div>

      {tags.length > 0 && (
        <div role="group" aria-label="Filter posts by tag" className="cluster-center gap-above-sm">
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
          {tags.map((t) => (
            <button
              key={t}
              type="button"
              aria-pressed={selectedTag.toLowerCase() === t.toLowerCase()}
              className={`category-chip${selectedTag.toLowerCase() === t.toLowerCase() ? ' active' : ''}`}
              onClick={() => {
                setSelectedTag((prev) => (prev.toLowerCase() === t.toLowerCase() ? '' : t));
                selectPostSlug('');
              }}
            >
              #{t}
            </button>
          ))}
        </div>
      )}
    </>
  );
}
