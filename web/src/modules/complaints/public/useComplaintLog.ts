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
import { publicFetch } from '../../../core/publicFetch.js';
import { usePagination } from '../../../core/Pagination.jsx';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { useResultAnnouncement, countFound } from '../../../public/useResultAnnouncement.js';
import { usePagedList } from '../../../core/usePagedList.js';
import type { PublicComplaint, Thrown } from '../types.js';
import type { PublicComplaintLogOut, PublicComplaintOut } from '../../../core/apiTypes/index.js';

const LOG_PAGE_SIZE = 100;

/** The public log book: its filters, the complaint that is open, and the lookup by number. */
export function useComplaintLog(recordSlug: string) {
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState<PublicComplaint | null>(null);
  const [linkErr, setLinkErr] = useState('');
  const [missing, setMissing] = useState(false);

  // Public complaint filing state

  const loadPage = useCallback(async (offset: number): Promise<PublicComplaint[]> => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const d = await publicFetch<PublicComplaintLogOut>(`/api/complaints/public-log${qs ? `?${qs}` : ''}`, { fallback: 'The complaint log could not be loaded.' });
    return d.items || [];
  }, [q, statusFilter]);
  const log = usePagedList(loadPage, { pageSize: LOG_PAGE_SIZE, delay: q ? 150 : 0 });
  const items: PublicComplaint[] = log.items;
  const pg = usePagination(items, 25);

  const detailHeadingRef = useViewFocus(selected?.id);
  usePageTitle(selected?.complaint_number);
  useResultAnnouncement(`${q}|${statusFilter}`, log.loading ? null : countFound(items.length, 'complaint'));
  const selectedKey = selected ? [selected.complaint_number, String(selected.id)] : null;
  const isOpen = Boolean(selectedKey?.includes(String(recordSlug)));
  useEffect(() => {
    if (!recordSlug) setSelected(null);
  }, [recordSlug]);

  useEffect(() => {
    setMissing(false);
    if (!recordSlug || isOpen) return undefined;
    const match = items.find((c) => c.complaint_number === recordSlug || String(c.id) === String(recordSlug));
    if (match) {
      setSelected(match);
      return undefined;
    }
    if (!log.loaded) return undefined;
    if (/^\d+$/.test(String(recordSlug))) {
      setMissing(true);
      return undefined;
    }
    // Linked complaints can be older than the entries loaded so far.
    let active = true;
    setLinkErr('');
    publicFetch<PublicComplaintOut>(`/api/complaints/public-lookup?number=${encodeURIComponent(recordSlug)}`, { fallback: 'Complaint not found' })
      .then((d) => { if (active) setSelected(d); })
      .catch((err: Thrown) => {
        if (!active) return;
        if (err.status === 404) setMissing(true);
        else setLinkErr(err.message);
      });
    return () => { active = false; };
  }, [recordSlug, isOpen, items, log.loaded]);

  return { q, setQ, statusFilter, setStatusFilter, selected, setSelected, linkErr, missing, log, items, pg, detailHeadingRef };
}
