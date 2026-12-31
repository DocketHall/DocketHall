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
import { useApi, useRows } from '../../../core/useApi.js';
import type { BlogCommentQueueOut, BlogPostOut, PublicBlogCategoryOut } from '../../../core/apiTypes/index.js';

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

/** Categories, posts and comments with their filters. */
export function useBlogData() {
  const [catFilter, setCatFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');
  const [commentFilter, setCommentFilter] = useState('pending');

  const params = new URLSearchParams();
  if (catFilter) params.set('category_id', catFilter);
  if (statusFilter) params.set('status', statusFilter);
  if (q.trim()) params.set('q', q.trim());
  const query = params.size ? `?${params}` : '';

  const categories = useApi<PublicBlogCategoryOut[]>('/api/blog/categories');
  const posts = useRows<BlogPostOut>(`/api/blog/posts${query}`);
  const comments = useLoaded<CommentQueue>('rows', `/api/blog/comments?status=${encodeURIComponent(commentFilter || 'all')}`, loadComments, { keep: true });
  const postsPg = usePagination(listOf(posts.data), 25);

  return {
    categories: listOf(categories.data), categoriesError: categories.error, retryCategories: categories.reload,
    posts: listOf(posts.data), postsError: posts.error, retryPosts: posts.reload, postsPg,
    commentData: comments.data ?? NO_COMMENTS, commentsError: comments.error, retryComments: comments.reload,
    postsLoaded: posts.data !== undefined, categoriesLoaded: categories.data !== undefined,
    catFilter, setCatFilter, statusFilter, setStatusFilter, q, setQ, commentFilter, setCommentFilter,
  };
}
