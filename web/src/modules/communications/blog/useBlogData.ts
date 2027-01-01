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

import { useState } from 'react';
import type { CommentQueue } from './types.js';
import { api } from '../../../core/api.js';
import { listOf, useLoaded } from '../../../core/loaded.js';
import { usePagination } from '../../../core/Pagination.jsx';
import { useRows } from '../../../core/useApi.js';
import type { BlogCommentQueueOut, BlogPostOut } from '../../../core/apiTypes/index.js';

const NO_COMMENTS: CommentQueue = { items: [], counts: { pending: 0, approved: 0, rejected: 0 } };
const PAGE = 500;

/** The whole queue, however many pages the server sends it in. */
async function loadComments(address: string): Promise<CommentQueue> {
  let { items, counts } = NO_COMMENTS;
  for (;;) {
    const page = await api<BlogCommentQueueOut>(`${address}&limit=${PAGE}&offset=${items.length}`);
    items = [...items, ...page.items];
    counts = page.counts;
    if (page.items.length < PAGE) return { items, counts };
  }
}

export type BlogPosts = ReturnType<typeof useBlogPosts>;

/** The posts that fit the filters. */
export function useBlogPosts() {
  const [filter, setFilter] = useState({ category: '', status: '', q: '' });
  const params = new URLSearchParams();
  if (filter.category) params.set('category_id', filter.category);
  if (filter.status) params.set('status', filter.status);
  if (filter.q.trim()) params.set('q', filter.q.trim());
  const { data, error, reload } = useRows<BlogPostOut>(`/api/blog/posts${params.size ? `?${params}` : ''}`);
  const posts = listOf(data);
  return {
    posts, loaded: data !== undefined, error, reload, pages: usePagination(posts, 25),
    filter, change: (next: Partial<typeof filter>) => setFilter((now) => ({ ...now, ...next })),
  };
}

/** The comments with the chosen status. */
export function useBlogComments() {
  const [status, setStatus] = useState('pending');
  const { data = NO_COMMENTS, error, reload } = useLoaded<CommentQueue>('rows', `/api/blog/comments?status=${encodeURIComponent(status || 'all')}`, loadComments, { keep: true });
  return { queue: data, error, reload, status, setStatus };
}
