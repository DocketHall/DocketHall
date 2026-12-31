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
import type { ApiError } from '../../../../core/api.js';
import type { PostDetail } from '../types.js';
import type { CommentMessage } from './useCommentForm.js';
import type { PublicBlogPostPageOut } from '../../../../core/apiTypes/index.js';

/** `setCMsg` must be stable: a change to it would reload the article. */
interface BlogPostRequest {
  activePostSlug: string;
  canManage: boolean;
  setCMsg: (message: CommentMessage) => void;
}

export function useBlogPost({ activePostSlug, canManage, setCMsg }: BlogPostRequest) {
  const [detail, setDetail] = useState<PostDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [settledSlug, setSettledSlug] = useState<string | null>(null);

  const detailSeqRef = useRef(0);

  // A quiet reload keeps the article, and any confirmation next to it, on screen.
  const loadPostDetail = useCallback(async ({ quiet = false } = {}) => {
    const seq = ++detailSeqRef.current;
    if (!activePostSlug) {
      setDetail(null);
      return;
    }
    if (!quiet) {
      setDetailLoading(true);
      setDetailError('');
      setCMsg({ text: '', isError: false });
    }
    try {
      const previewQs = canManage ? '?preview=1' : '';
      const d = await publicFetch<PublicBlogPostPageOut>(`/api/blog/public/posts/${encodeURIComponent(activePostSlug)}${previewQs}`);
      if (seq !== detailSeqRef.current) return;
      setDetail(d);
    } catch (err) {
      if (seq !== detailSeqRef.current || quiet) return;
      setDetail(null);
      const failed = err as ApiError; // publicFetch throws nothing else that has a status
      setDetailError(failed.status === 404 ? '' : failed.message);
    } finally {
      if (seq === detailSeqRef.current) {
        setDetailLoading(false);
        setSettledSlug(activePostSlug);
      }
    }
  }, [activePostSlug, canManage, setCMsg]);

  useEffect(() => {
    void loadPostDetail();
  }, [loadPostDetail]);

  return { detail, detailLoading, detailError, settledSlug, loadPostDetail };
}
