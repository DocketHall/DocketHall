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

import { usePublicApi } from '../../../../core/usePublicApi.js';
import type { ApiError } from '../../../../core/api.js';
import type { PublicBlogPostPageOut } from '../../../../core/apiTypes/index.js';

/** The article that the address names, if any. Staff also see one that is not published yet. */
export function useBlogPost({ activePostSlug, canManage }: { activePostSlug: string; canManage: boolean }) {
  const { data, failure, error, loading, reload } = usePublicApi<PublicBlogPostPageOut>(
    activePostSlug ? `/api/blog/public/posts/${encodeURIComponent(activePostSlug)}${canManage ? '?preview=1' : ''}` : null,
  );
  const missing = (failure as ApiError | null)?.status === 404;
  // A reload that fails keeps the article, and any confirmation next to it, on screen.
  return { detail: missing ? null : data ?? null, detailLoading: loading, detailError: missing || data ? '' : error, reloadPost: reload };
}
