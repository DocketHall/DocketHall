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
import { jsonReq } from './jsonReq.js';

/** `setCMsg` must be stable: a change to it would reload the article. */
export function useBlogPost({ activePostSlug, canManage, setCMsg }) {
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [settledSlug, setSettledSlug] = useState(null);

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
      const d = await jsonReq(`/api/blog/public/posts/${encodeURIComponent(activePostSlug)}${previewQs}`);
      if (seq !== detailSeqRef.current) return;
      setDetail(d);
    } catch (err) {
      if (seq !== detailSeqRef.current || quiet) return;
      setDetail(null);
      setDetailError(err.status === 404 ? '' : err.message);
    } finally {
      if (seq === detailSeqRef.current) {
        setDetailLoading(false);
        setSettledSlug(activePostSlug);
      }
    }
  }, [activePostSlug, canManage, setCMsg]);

  useEffect(() => {
    loadPostDetail();
  }, [loadPostDetail]);

  return { detail, detailLoading, detailError, settledSlug, loadPostDetail };
}
