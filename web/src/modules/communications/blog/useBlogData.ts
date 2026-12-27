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

import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react';
import { useAssistantChanges } from '../../../core/assistantChanges.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { BlogCategory, BlogPost, CommentQueue, PostForm, QueuedComment } from './types.js';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { usePagination } from '../../../core/Pagination.jsx';

/** Categories, posts and comments with their filters, reloaded after assistant actions. */
export function useBlogData(setPostForm: Dispatch<SetStateAction<PostForm>>, showToast: ShowToast) {
  const [categories, setCategories] = useState<BlogCategory[]>([]);
  const [posts, setPosts] = useState<BlogPost[]>([]);
  const [loaded, setLoaded] = useState({ posts: false, categories: false });
  const postsPg = usePagination(posts, 25);
  const [postsError, setPostsError] = useState('');
  const [commentsError, setCommentsError] = useState('');
  const [commentData, setCommentData] = useState<CommentQueue>({ items: [], counts: { pending: 0, approved: 0, rejected: 0 } });
  const [catFilter, setCatFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');
  const [commentFilter, setCommentFilter] = useState('pending');

  const loadCategories = useCallback(async () => {
    const rows = await api('/api/blog/categories');
    const list = Array.isArray(rows) ? rows : [];
    setCategories(list);
    setLoaded((prev) => ({ ...prev, categories: true }));
    setPostForm((f) => {
      if (f.category_id || !list.length) return f;
      return { ...f, category_id: String(list[0].id) };
    });
  }, [setPostForm]);

  const postsSeqRef = useRef(0);
  const loadPosts = useCallback(async () => {
    const seq = ++postsSeqRef.current;
    const params = new URLSearchParams();
    if (catFilter) params.set('category_id', catFilter);
    if (statusFilter) params.set('status', statusFilter);
    if (q.trim()) params.set('q', q.trim());
    const qs = params.toString() ? `?${params.toString()}` : '';
    try {
      const rows = await fetchAllPages(`/api/blog/posts${qs}`);
      if (seq !== postsSeqRef.current) return;
      setPosts(rows);
      setLoaded((prev) => ({ ...prev, posts: true }));
      setPostsError('');
    } catch (err) {
      if (seq !== postsSeqRef.current) return;
      setPosts([]);
      setPostsError((err as Error /* the request throws nothing else */).message);
    }
  }, [catFilter, statusFilter, q]);

  const commentsSeqRef = useRef(0);
  const loadComments = useCallback(async () => {
    const seq = ++commentsSeqRef.current;
    const status = encodeURIComponent(commentFilter || 'all');
    try {
      const items: QueuedComment[] = [];
      let counts = { pending: 0, approved: 0, rejected: 0 };
      for (;;) {
        const d = await api(`/api/blog/comments?status=${status}&limit=500&offset=${items.length}`);
        const batch = Array.isArray(d?.items) ? d.items : [];
        items.push(...batch);
        counts = d?.counts || counts;
        if (batch.length < 500) break;
      }
      if (seq !== commentsSeqRef.current) return;
      setCommentData({ items, counts });
      setCommentsError('');
    } catch (err) {
      if (seq !== commentsSeqRef.current) return;
      setCommentData((prev) => ({ ...prev, items: [] }));
      setCommentsError((err as Error /* api() throws nothing else */).message);
    }
  }, [commentFilter]);

  useEffect(() => {
    loadCategories().catch((e: Error) => showToast(e.message, 'error'));
  }, [loadCategories, showToast]);

  useEffect(() => {
    loadPosts();
  }, [loadPosts]);

  useEffect(() => {
    loadComments();
  }, [loadComments]);

  useAssistantChanges(() => Promise.all([loadPosts(), loadCategories(), loadComments()]));

  return {
    categories, posts, loaded, postsPg, postsError, commentsError, commentData,
    catFilter, setCatFilter, statusFilter, setStatusFilter, q, setQ,
    commentFilter, setCommentFilter, loadCategories, loadPosts, loadComments,
  };
}
