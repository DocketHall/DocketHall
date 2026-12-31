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

import { useMemo } from 'react';
import { listOf, together, useSettled } from '../../../../core/loaded.js';
import { usePublicApi, usePublicFeed, usePublicRows } from '../../../../core/usePublicApi.js';
import { usePagination } from '../../../../core/Pagination.jsx';
import type { BlogCategory, ReadPost } from '../types.js';
import type { BlogPostOut, PublicBlogCategoryOut, PublicBlogOut } from '../../../../core/apiTypes/index.js';

interface FeedFilter {
  liveEdit: boolean;
  canManage: boolean;
  selectedCat: string;
  selectedTag: string;
  q: string;
}

const FEED = { rowsOf: (feed: PublicBlogOut) => feed.posts, moreAfter: (feed: PublicBlogOut) => Boolean(feed.has_more) };

/** Each tag once, as it was first written. */
function tagsOf(posts: ReadPost[]): string[] {
  const found = new Map<string, string>();
  for (const tag of posts.flatMap((p) => p.tags || [])) if (tag && !found.has(tag.toLowerCase())) found.set(tag.toLowerCase(), tag);
  return [...found.values()].sort((a, b) => a.localeCompare(b));
}

/** What the public sees, from the address with these filters. */
function usePublished(on: boolean, selectedCat: string, selectedTag: string, q: string) {
  const params = new URLSearchParams();
  if (selectedCat) params.set('category', selectedCat);
  if (selectedTag) params.set('tag', selectedTag);
  if (q) params.set('q', q);
  const query = params.size ? `?${params}` : '';
  const feed = usePublicFeed<PublicBlogOut, ReadPost>(on ? `/api/blog/public${query}` : null, FEED, { keep: true });
  return { ...feed, posts: feed.items, categories: listOf(feed.first?.categories), tags: listOf(feed.first?.tags) };
}

/** Every post, drafts too, for staff who edit on the page itself. */
function useEditable(on: boolean, selectedCat: string, selectedTag: string, q: string) {
  const cats = usePublicApi<PublicBlogCategoryOut[]>(on ? '/api/blog/categories' : null);
  const all = usePublicRows<BlogPostOut>(on ? `/api/blog/posts${q ? `?q=${encodeURIComponent(q)}` : ''}` : null, { keep: true });
  const shown = useMemo(() => {
    const posts: ReadPost[] = listOf(all.data);
    const tagged = selectedTag ? posts.filter((p) => (p.tags || []).some((t) => t.toLowerCase() === selectedTag.toLowerCase())) : posts;
    const inCategory = (slug: string) => tagged.filter((p) => p.category_slug === slug);
    return {
      posts: selectedCat ? inCategory(selectedCat) : tagged,
      // Drafts are listed here too, so the number is of the posts listed, not of those the public sees.
      categories: listOf(cats.data).map((c: BlogCategory) => ({ ...c, published_count: inCategory(c.slug).length })),
      tags: tagsOf(posts),
    };
  }, [all.data, cats.data, selectedCat, selectedTag]);
  return { ...shown, ...together(cats, all), stale: all.stale };
}

export function useBlogFeed({ liveEdit, canManage, selectedCat, selectedTag, q }: FeedFilter) {
  const editing = liveEdit && canManage;
  const search = useSettled(q.trim(), 150);
  const published = usePublished(!editing, selectedCat, selectedTag, search);
  const editable = useEditable(editing, selectedCat, selectedTag, search);
  const feed = editing ? editable : published;
  const postsPg = usePagination(feed.posts, 12);
  return {
    categories: feed.categories, posts: feed.posts, postsPg, tags: feed.tags, loading: feed.loading || feed.stale || search !== q.trim(),
    feedError: feed.error || (editing ? '' : published.moreError), loadFeed: feed.reload, hasMore: !editing && published.hasMore, moreBusy: published.asking, loadMorePosts: published.loadMore,
  };
}
