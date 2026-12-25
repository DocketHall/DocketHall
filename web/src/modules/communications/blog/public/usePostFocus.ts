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

import { usePageTitle } from '../../../../core/pageTitle.js';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from '../../../../public/useResultAnnouncement.js';
import type { PostDetail } from '../types.js';

interface PostFocusOptions {
  activePostSlug: string;
  detail: PostDetail | null;
  detailLoading: boolean;
  settledSlug: string | null;
  loading: boolean;
  resultKey: string;
  postCount: number;
}

/** Focus, page title and result announcements for the list and article views. */
export function usePostFocus({ activePostSlug, detail, detailLoading, settledSlug, loading, resultKey, postCount }: PostFocusOptions) {
  const openPost = detail?.post && detail.post.slug === activePostSlug ? detail.post : null;
  // Until the request for this slug has finished, "not found" is not known yet.
  const postPending = detailLoading || (!openPost && settledSlug !== activePostSlug);
  const postHeadingRef = useViewFocus(activePostSlug, { ready: activePostSlug ? !postPending : !loading });
  usePageTitle(activePostSlug ? openPost?.title : null);
  useResultAnnouncement(resultKey, loading ? null : countFound(postCount, 'post'));

  return { postPending, postHeadingRef };
}
