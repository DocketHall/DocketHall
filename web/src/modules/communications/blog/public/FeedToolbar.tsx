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
import SearchForm from '../../../../core/SearchForm.jsx';
import FeedFilters, { type FeedFiltersProps } from './FeedFilters.jsx';
import SubscribeForm from './SubscribeForm.jsx';
import type { useSubscribe } from './useSubscribe.js';
import { SEARCH_LENGTH } from '../../../../core/searchWords.js';

interface FeedToolbarProps {
  q: string;
  setQ: (q: string) => void;
  subscribe: ReturnType<typeof useSubscribe>;
  filters: FeedFiltersProps;
}

export default function FeedToolbar({ q, setQ, subscribe, filters }: FeedToolbarProps) {
  const { subOpen, setSubOpen, ...subscribeForm } = subscribe;
  const rssUrl = filters.selectedCat
    ? `/api/blog/rss.xml?category=${encodeURIComponent(filters.selectedCat)}`
    : '/api/blog/rss.xml';
  return (
    <div className="card flush-bottom">
      <div className="between gap-below">
        <p className="muted flush">
          Read city articles, community stories, RSS feeds, and share moderated comments.
        </p>
        <div className="actions">
          <SearchForm label="Blog posts">
            <input maxLength={SEARCH_LENGTH} aria-label="Search blog posts"
              type="search"
              placeholder="Search blog posts…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="min-lg"
            />
          </SearchForm>
          <a href={rssUrl} target="_blank" rel="noreferrer" className="btn sm">
            RSS Feed
          <span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" aria-expanded={subOpen} onClick={() => setSubOpen((v) => !v)}>
            {subOpen ? 'Close Subscribe' : 'Subscribe by Email'}
          </button>
        </div>
      </div>
      {subOpen && <SubscribeForm {...subscribeForm} />}

      <FeedFilters {...filters} />
    </div>
  );
}
