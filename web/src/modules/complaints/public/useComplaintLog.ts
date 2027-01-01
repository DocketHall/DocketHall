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

import { useEffect, useState } from 'react';
import { useSettled } from '../../../core/loaded.js';
import { usePublicApi, usePublicFeed } from '../../../core/usePublicApi.js';
import { usePagination } from '../../../core/Pagination.jsx';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { useResultAnnouncement, countFound } from '../../../public/useResultAnnouncement.js';
import type { PublicComplaint, Thrown } from '../types.js';
import type { PublicComplaintLogOut, PublicComplaintOut } from '../../../core/apiTypes/index.js';

/** The server sends pages of 100. */
const LOG_PAGES = { rowsOf: (log: PublicComplaintLogOut) => log.items, moreAfter: (log: PublicComplaintLogOut) => log.items.length >= 100 };

/** The entries that match a search and a status. */
function useLogPages(q: string, statusFilter: string) {
  const search = useSettled(q.trim(), 150);
  const params = new URLSearchParams();
  if (search) params.set('q', search);
  if (statusFilter) params.set('status', statusFilter);
  const pages = usePublicFeed<PublicComplaintLogOut, PublicComplaint>(
    `/api/complaints/public-log${params.size ? `?${params}` : ''}`, LOG_PAGES, { keep: true, fallback: 'The complaint log could not be loaded.' },
  );
  return { ...pages, loading: pages.asking || search !== q.trim(), error: pages.error || pages.moreError };
}

/** The complaint that the address names, until it is open. */
function useLinkedComplaint(wanted: string, log: ReturnType<typeof useLogPages>) {
  const listed = wanted ? log.items.find((c) => c.complaint_number === wanted || String(c.id) === wanted) : undefined;
  const notListed = Boolean(wanted) && !listed && log.first !== undefined;
  const isId = /^\d+$/.test(wanted);
  // Linked complaints can be older than the entries loaded so far.
  const linked = usePublicApi<PublicComplaintOut>(
    notListed && !isId ? `/api/complaints/public-lookup?number=${encodeURIComponent(wanted)}` : null, { fallback: 'Complaint not found' },
  );
  const linkedFailure: Thrown | null = linked.failure;
  const unknownNumber = linkedFailure?.status === 404;
  const missing = isId ? notListed && !log.asking : unknownNumber;
  return { found: listed ?? linked.data, missing, linkErr: unknownNumber ? '' : linked.error };
}

/** The public log book: its filters, the complaint that is open, and the lookup by number. */
export function useComplaintLog(recordSlug: string) {
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState<PublicComplaint | null>(null);

  const log = useLogPages(q, statusFilter);
  const { items } = log;
  const pg = usePagination(items, 25);

  const detailHeadingRef = useViewFocus(selected?.id);
  usePageTitle(selected?.complaint_number);
  useResultAnnouncement(`${q}|${statusFilter}`, log.loading ? null : countFound(items.length, 'complaint'));
  const selectedKey = selected ? [selected.complaint_number, String(selected.id)] : null;
  const isOpen = Boolean(selectedKey?.includes(String(recordSlug)));
  useEffect(() => {
    if (!recordSlug) setSelected(null);
  }, [recordSlug]);

  const { found, missing, linkErr } = useLinkedComplaint(isOpen ? '' : recordSlug, log);
  useEffect(() => { if (found) setSelected(found); }, [found]);

  return { q, setQ, statusFilter, setStatusFilter, selected, setSelected, linkErr, missing, log, items, pg, detailHeadingRef };
}
