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

import { useCallback, useEffect, useState } from 'react';
import { publicData } from '../../../../core/publicRequest.js';
import { useResultAnnouncement, countFound } from '../../../../public/useResultAnnouncement.js';
import { publicFetch } from '../../../../core/publicFetch.js';
import { usePagedList } from '../../../../core/usePagedList.js';

import type { Notice } from '../../types.js';

const NOTICES_PAGE_SIZE = 100;

/** The accessible versions of notices' attachments, by where each stands. */
interface Companions {
  items?: { source_id: number | string; web_only?: boolean }[];
  updating?: { source_id: number | string }[];
  archived?: { source_id: number | string; url: string }[];
}

/** Published notices for the category and search, and which of them have an accessible version. */
export function useNoticeList({ cat, q }: { cat: string; q: string }) {
  const [companionIds, setCompanionIds] = useState(() => new Set<number>());
  const [webOnlyIds, setWebOnlyIds] = useState(() => new Set<number>());
  const [updatingIds, setUpdatingIds] = useState(() => new Set<number>());
  const [archivedEntries, setArchivedEntries] = useState(() => new Map<number, string>());

  const loadPage = useCallback(async (offset: number) => {
    const params = new URLSearchParams();
    if (cat) params.set('category', cat);
    if (q.trim()) params.set('q', q.trim());
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const rows = await publicFetch(`/api/notices/public${qs ? `?${qs}` : ''}`, { fallback: 'Notices could not be loaded.' });
    return Array.isArray(rows) ? rows : [];
  }, [cat, q]);
  const list = usePagedList(loadPage, { pageSize: NOTICES_PAGE_SIZE, delay: q ? 150 : 0 });
  const items: Notice[] = list.items;
  useResultAnnouncement(`${cat}|${q}`, list.loading ? null : countFound(items.length, 'notice'));

  useEffect(() => {
    publicData('/api/pdf/public/companions?source_type=notice', { items: [] })
      .then((d: Companions) => {
        setCompanionIds(new Set((d.items || []).map((c) => Number(c.source_id))));
        setWebOnlyIds(new Set((d.items || []).filter((c) => c.web_only).map((c) => Number(c.source_id))));
        setUpdatingIds(new Set((d.updating || []).map((c) => Number(c.source_id))));
        setArchivedEntries(new Map((d.archived || []).map((c) => [Number(c.source_id), c.url])));
      })
      .catch(() => setCompanionIds(new Set<number>()));
  }, []);

  return { list, items, companionIds, webOnlyIds, updatingIds, archivedEntries };
}
