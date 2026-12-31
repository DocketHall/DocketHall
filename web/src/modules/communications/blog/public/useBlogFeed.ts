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

import { useCallback, useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../../../core/publicFetch.js';
import { fetchAllPages } from '../../../../core/fetchAllPages.js';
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

export function useBlogFeed({ liveEdit, canManage, selectedCat, selectedTag, q }: FeedFilter) {
  const [categories, setCategories] = useState<BlogCategory[]>([]);
  const [posts, setPosts] = useState<ReadPost[]>([]);
  const postsPg = usePagination(posts, 12);
  const [tags, setTags] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedError, setFeedError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [moreBusy, setMoreBusy] = useState(false);

  const feedSeqRef = useRef(0);

  const publicFeedUrl = useCallback((offset = 0) => {
    const params = new URLSearchParams();
    if (selectedCat) params.set('category', selectedCat);
    if (selectedTag) params.set('tag', selectedTag);
    if (q.trim()) params.set('q', q.trim());
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    return `/api/blog/public${qs ? `?${qs}` : ''}`;
  }, [selectedCat, selectedTag, q]);

  const loadFeed = useCallback(async () => {
    const seq = ++feedSeqRef.current;
    setLoading(true);
    setFeedError('');
    try {
      if (liveEdit && canManage) {
        const [cats, allPosts] = await Promise.all([
          publicFetch<PublicBlogCategoryOut[]>('/api/blog/categories'),
          fetchAllPages<BlogPostOut>(`/api/blog/posts${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ''}`),
        ]);
        if (seq !== feedSeqRef.current) return;
        const catList = Array.isArray(cats) ? cats : [];
        let postList: ReadPost[] = Array.isArray(allPosts) ? allPosts : [];
        if (selectedTag) {
          postList = postList.filter((p) => (p.tags || []).some((t) => t.toLowerCase() === selectedTag.toLowerCase()));
        }
        // Drafts are listed here too, so the number is of the posts listed, not of those the public sees.
        const inCategory = (slug: string) => postList.filter((p) => p.category_slug === slug);
        const tagSet = new Map<string, string>();
        (Array.isArray(allPosts) ? allPosts : []).forEach((p: ReadPost) => {
          (p.tags || []).forEach((t) => {
            if (t && !tagSet.has(t.toLowerCase())) tagSet.set(t.toLowerCase(), t);
          });
        });
        setCategories(catList.map((c: BlogCategory) => ({ ...c, published_count: inCategory(c.slug).length })));
        setPosts(selectedCat ? inCategory(selectedCat) : postList);
        setHasMore(false);
        setTags(Array.from(tagSet.values()).sort((a, b) => a.localeCompare(b)));
      } else {
        const d = await publicFetch<PublicBlogOut>(publicFeedUrl());
        if (seq !== feedSeqRef.current) return;
        setCategories(Array.isArray(d.categories) ? d.categories : []);
        setPosts(Array.isArray(d.posts) ? d.posts : []);
        setHasMore(Boolean(d.has_more));
        setTags(Array.isArray(d.tags) ? d.tags : []);
      }
    } catch (err) {
      if (seq !== feedSeqRef.current) return;
      setPosts([]);
      setHasMore(false);
      setFeedError((err as Error /* the requests throw nothing else */).message);
    } finally {
      if (seq === feedSeqRef.current) setLoading(false);
    }
  }, [liveEdit, canManage, selectedCat, selectedTag, q, publicFeedUrl]);

  const loadMorePosts = async () => {
    const seq = feedSeqRef.current;
    setMoreBusy(true);
    try {
      const d = await publicFetch<PublicBlogOut>(publicFeedUrl(posts.length));
      if (seq !== feedSeqRef.current) return;
      const next = Array.isArray(d.posts) ? d.posts : [];
      setPosts((prev) => [...prev, ...next.filter((p: ReadPost) => !prev.some((x) => x.id === p.id))]);
      setHasMore(Boolean(d.has_more));
    } catch (err) {
      if (seq === feedSeqRef.current) setFeedError((err as Error /* the requests throw nothing else */).message);
    } finally {
      setMoreBusy(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(() => loadFeed(), q ? 150 : 0);
    return () => clearTimeout(t);
  }, [loadFeed, q]);

  return {
    categories, posts, postsPg, tags, loading, feedError, hasMore, moreBusy, loadFeed, loadMorePosts,
  };
}
