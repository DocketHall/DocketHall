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
import { useFeature } from '../../core/features.js';
import { api, formatDate, formatSize, formatDateOnly, formatTime12h } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useToast } from '../../core/toast.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { pushAppUrl } from '../../core/useUrlTab.js';
import LoadError from '../../core/LoadError.jsx';
import { useDetailFromUrl } from '../../core/useDetailFromUrl.js';
import { usePagedList } from '../../core/usePagedList.js';
import { COMPLAINT_STATUSES, ComplaintStatusBadge } from './constants.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';

const LOG_PAGE_SIZE = 100;

export default function ComplaintLogPage({ initialId = null }) {
  const novOn = useFeature('complaints', 'nov_enforcement');
  const showToast = useToast();
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState(null);

  const loadPage = useCallback(async (offset) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    if (offset) params.set('offset', String(offset));
    const qs = params.toString();
    const data = await api(`/api/complaints/public-log${qs ? `?${qs}` : ''}`);
    return data.items || [];
  }, [q, statusFilter]);
  const log = usePagedList(loadPage, { pageSize: LOG_PAGE_SIZE, delay: q ? 150 : 0 });
  const { items } = log;
  const pg = usePagination(items, 25);

  const detailHeadingRef = useViewFocus(selected?.id);
  usePageTitle(selected ? selected.complaint_number : '');

  function selectCase(c, pushUrl = true) {
    setSelected(c);
    const target = c ? `/app/complaints-log/${c.id}` : '/app/complaints-log';
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
  }

  useEffect(() => {
    setSelected((prev) => (prev ? items.find((r) => r.id === prev.id) || prev : null));
  }, [items]);

  useDetailFromUrl({
    initialId,
    selectedId: selected?.id,
    items,
    ready: log.loaded,
    onOpen: (c) => selectCase(c, false),
    onClose: () => setSelected(null),
    fetchOne: () => Promise.reject(new Error('That complaint is not among the most recent entries. Search for its number.')),
    onError: (err) => showToast(err.message, 'error'),
  });

  return (
    <div className="u-display-flex u-dir-column u-gap-100">
      <div>
        <h1 className="u-m-0">Complaint Log Book</h1>
        <p className="muted u-m-p25rem-0-0">
          Official log of written, anonymous, and investigated oral complaints and their final resolutions.
          Complainant names and confidential data are excluded per applicable public-records law.
        </p>
      </div>

      <div className="card u-display-flex u-wrap-wrap u-gap-75">
        <input aria-label="Search complaint #, property, ordinance, conduct, resolution"
          className="input u-flex-1-1-240px"
          placeholder="Search complaint #, property, ordinance, conduct, resolution..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select aria-label="Status Filter"
          className="input u-w-auto"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          {COMPLAINT_STATUSES.filter((s) => s.value !== 'submitted').map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
      </div>

      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <div className="card u-scroll-x" role="region" aria-label="Complaint log" tabIndex={0}>
          {log.error && <LoadError message={log.error} onRetry={log.reload} />}
          {log.loading && !items.length ? (
            <LoadingSkeleton variant="table" label="Loading complaint log…" />
          ) : items.length === 0 ? !log.error && (
            <EmptyState>No complaints in the log book match the current filters.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="Complaint Log Book (scrollable)" tabIndex={0} className="u-scroll-x">
            <DataTable aria-label="Complaint Log Book" className="u-w-full u-border-collapse-collapse">
              <thead>
                <tr className="u-text-align-left u-border-bottom-1px-solid-gray-200">
                  <th scope="col" className="u-p-p5rem-p5rem">Complaint #</th>
                  <th scope="col" className="u-p-p5rem-p5rem">Received</th>
                  <th scope="col" className="u-p-p5rem-p5rem">Channel</th>
                  <th scope="col" className="u-p-p5rem-p5rem">Property / Subject</th>
                  <th scope="col" className="u-p-p5rem-p5rem">Ordinance</th>
                  <th scope="col" className="u-p-p5rem-p5rem">Status</th>
                  <th scope="col" className="u-p-p5rem-p5rem">Resolution</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((c) => (
                  <tr
                    key={c.id}
                    onClick={() => selectCase(c)}
                    style={{
                      cursor: 'pointer',
                      borderBottom: '1px solid var(--cd-gray-100)',
                      background: selected?.id === c.id ? 'var(--cd-blue-50)' : 'transparent',
                    }}
                  >
                    <td className="u-p-p5rem-p5rem u-white-space-nowrap u-fw-500">
                      <button type="button" className="link-btn" data-focus-key={`log-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); selectCase(c); }}>
                        {c.complaint_number}
                      </button>
                    </td>
                    <td className="u-p-p5rem-p5rem u-white-space-nowrap">
                      {formatDate(c.created_at)}
                    </td>
                    <td className="u-p-p5rem-p5rem u-text-transform-capitalize">
                      {c.intake_channel}
                    </td>
                    <td className="u-p-p5rem-p5rem">
                      {c.subject_property_address || c.subject_person_name || '—'}
                    </td>
                    <td className="u-p-p5rem-p5rem">{c.ordinance_section || '—'}</td>
                    <td className="u-p-p5rem-p5rem">
                      <ComplaintStatusBadge status={c.status} />
                    </td>
                    <td className="u-p-p5rem-p5rem u-maxw-240px">
                      {c.final_resolution ? (
                        <span>{c.final_resolution.slice(0, 80)}{c.final_resolution.length > 80 ? '…' : ''}</span>
                      ) : (
                        <span className="muted">Pending</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={pg.page}
              totalPages={pg.totalPages}
              totalItems={pg.totalItems}
              pageSize={pg.pageSize}
              onPageChange={pg.setPage}
              onPageSizeChange={pg.setPageSize}
              more={log}
            />
            </>
          )}
        </div>

        {selected && (
          <div className="card u-display-flex u-dir-column u-gap-75">
            <div className="u-display-flex u-justify-space-between u-items-center">
              <h2 ref={detailHeadingRef} tabIndex={-1} className="u-m-0">{selected.complaint_number}</h2>
              <button type="button" className="btn sm" onClick={() => selectCase(null)}>
                Close
              </button>
            </div>
            <div><ComplaintStatusBadge status={selected.status} /></div>

            <div className="u-display-grid u-gap-50 u-fs-90">
              <div><strong>Property / Location:</strong> {selected.subject_property_address || '—'}</div>
              <div><strong>Person(s) Involved:</strong> {selected.subject_person_name || '—'}</div>
              <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
              <div><strong>Date Observed:</strong> {selected.date_observed || '—'}</div>
              <div><strong>Assisting Agency:</strong> {selected.assisting_agency || 'City Staff'}</div>
            </div>

            <div>
              <div className="muted u-fs-75">Conduct Complained About</div>
              <div className="u-white-space-pre-wrap">{selected.conduct_description}</div>
            </div>

            {selected.investigation_report && (
              <div className="u-border-top-1px-solid-gray-200 u-pt-75">
                <div className="muted u-fs-75">
                  Written Investigation Report
                </div>
                <div className="u-white-space-pre-wrap">{selected.investigation_report}</div>
              </div>
            )}

            {novOn && selected.nov_issued_at && (
              <div
                className="u-bg-red-50 u-border-1px-solid-red-200 u-radius-6px u-p-75 u-fs-80"
              >
                <strong>Notice of Violation</strong>
                <div>Issued: {formatDate(selected.nov_issued_at)} by {selected.nov_issuing_official}</div>
                {selected.nov_violation_datetime && <div>Date of Violation: {[formatDateOnly(selected.nov_violation_datetime), formatTime12h(selected.nov_violation_datetime.split('T')[1])].filter(Boolean).join(' at ')}</div>}
                <div>Compliance Deadline: {formatDateOnly(selected.nov_compliance_deadline)}</div>
                {selected.nov_required_action && (
                  <div className="u-mt-25">{selected.nov_required_action}</div>
                )}
              </div>
            )}

            {selected.final_resolution && (
              <div
                className="u-bg-green-50 u-border-1px-solid-green-200 u-radius-6px u-p-75 u-fs-80"
              >
                <strong>Final Resolution</strong>
                <div className="u-white-space-pre-wrap u-mt-25">{selected.final_resolution}</div>
              </div>
            )}

            {(selected.documents || []).length > 0 && (
              <div className="u-border-top-1px-solid-gray-200 u-pt-75">
                <div className="muted u-fs-75 u-mb-50">
                  Public Documents
                </div>
                <ul className="u-list-style-none u-p-0 u-m-0 u-display-grid u-gap-25">
                  {selected.documents.map((d) => (
                    <li key={d.id}>
                      <a
                        href={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {d.filename}
                      <span className="sr-only"> (opens in new tab)</span></a>{' '}
                      <span className="muted u-fs-75">
                        ({d.doc_category}, {formatSize(d.size_bytes)})
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
