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
import { useSettled } from '../../../../core/loaded.js';
import { usePublicApi, usePublicFeed } from '../../../../core/usePublicApi.js';
import { useResultAnnouncement, countFound } from '../../../../public/useResultAnnouncement.js';

import type { Notice } from '../../types.js';
import type { PublicCompanionsOut, PublicNoticeOut } from '../../../../core/apiTypes/index.js';

/** The server sends pages of 100. */
const PAGES = { rowsOf: (rows: PublicNoticeOut[]) => rows, moreAfter: (rows: PublicNoticeOut[]) => rows.length >= 100 };

/** Published notices for the category and search, and which of them have an accessible version. */
export function useNoticeList({ cat, q }: { cat: string; q: string }) {
  const search = useSettled(q.trim(), 150);

  const params = new URLSearchParams();
  if (cat) params.set('category', cat);
  if (search) params.set('q', search);
  const pages = usePublicFeed<PublicNoticeOut[], PublicNoticeOut>(
    `/api/notices/public${params.size ? `?${params}` : ''}`, PAGES, { keep: true, fallback: 'Notices could not be loaded.' },
  );
  const list = { ...pages, loading: pages.asking || search !== q.trim(), error: pages.error || pages.moreError };
  const items: Notice[] = list.items;
  useResultAnnouncement(`${cat}|${q}`, list.loading ? null : countFound(items.length, 'notice'));

  // Without this answer the notices are shown all the same, only without their other versions.
  const { data: versions } = usePublicApi<PublicCompanionsOut>('/api/pdf/public/companions?source_type=notice');
  const companions = useMemo(() => {
    const idsOf = (rows?: { source_id: number | string }[]) => new Set((rows || []).map((c) => Number(c.source_id)));
    return {
      companionIds: idsOf(versions?.items),
      webOnlyIds: idsOf(versions?.items.filter((c) => c.web_only)),
      updatingIds: idsOf(versions?.updating),
      archivedEntries: new Map((versions?.archived || []).map((c) => [Number(c.source_id), c.url])),
    };
  }, [versions]);

  return { list, items, ...companions };
}
