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
import { LoadMore } from '../records/shared/ListStatus.jsx';
import { useDetailFromUrl } from '../records/shared/useDetailFromUrl.js';
import { usePagedList } from '../records/shared/usePagedList.js';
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
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <h1 style={{ margin: 0 }}>Complaint Log Book</h1>
        <p className="muted" style={{ margin: '4px 0 0' }}>
          Official log of written, anonymous, and investigated oral complaints and their final resolutions.
          Complainant names and confidential data are excluded per applicable public-records law.
        </p>
      </div>

      <div className="card" style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
        <input aria-label="Search complaint #, property, ordinance, conduct, resolution"
          className="input"
          style={{ flex: '1 1 240px' }}
          placeholder="Search complaint #, property, ordinance, conduct, resolution..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select aria-label="Status Filter"
          className="input"
          style={{ width: 'auto' }}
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
        <div className="card" role="region" aria-label="Complaint log" tabIndex={0} style={{ overflowX: 'auto' }}>
          {log.error && <LoadError message={log.error} onRetry={log.reload} />}
          {log.loading && !items.length ? (
            <LoadingSkeleton variant="table" label="Loading complaint log…" />
          ) : items.length === 0 ? !log.error && (
            <EmptyState>No complaints in the log book match the current filters.</EmptyState>
          ) : (
            <>
            <div role="region" aria-label="Complaint Log Book (scrollable)" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Complaint Log Book" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
                  <th scope="col" style={{ padding: '8px 6px' }}>Complaint #</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Received</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Channel</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Property / Subject</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Ordinance</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Status</th>
                  <th scope="col" style={{ padding: '8px 6px' }}>Resolution</th>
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
                    <td style={{ padding: '8px 6px', whiteSpace: 'nowrap', fontWeight: 500 }}>
                      <button type="button" className="link-btn" data-focus-key={`log-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); selectCase(c); }}>
                        {c.complaint_number}
                      </button>
                    </td>
                    <td style={{ padding: '8px 6px', whiteSpace: 'nowrap' }}>
                      {formatDate(c.created_at)}
                    </td>
                    <td style={{ padding: '8px 6px', textTransform: 'capitalize' }}>
                      {c.intake_channel}
                    </td>
                    <td style={{ padding: '8px 6px' }}>
                      {c.subject_property_address || c.subject_person_name || '—'}
                    </td>
                    <td style={{ padding: '8px 6px' }}>{c.ordinance_section || '—'}</td>
                    <td style={{ padding: '8px 6px' }}>
                      <ComplaintStatusBadge status={c.status} />
                    </td>
                    <td style={{ padding: '8px 6px', maxWidth: 240 }}>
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
            />
            <LoadMore list={log} noun="complaints" />
            </>
          )}
        </div>

        {selected && (
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h2 ref={detailHeadingRef} tabIndex={-1} style={{ margin: 0 }}>{selected.complaint_number}</h2>
              <button type="button" className="btn sm" onClick={() => selectCase(null)}>
                Close
              </button>
            </div>
            <div><ComplaintStatusBadge status={selected.status} /></div>

            <div style={{ display: 'grid', gap: 6, fontSize: '.875rem' }}>
              <div><strong>Property / Location:</strong> {selected.subject_property_address || '—'}</div>
              <div><strong>Person(s) Involved:</strong> {selected.subject_person_name || '—'}</div>
              <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
              <div><strong>Date Observed:</strong> {selected.date_observed || '—'}</div>
              <div><strong>Assisting Agency:</strong> {selected.assisting_agency || 'City Staff'}</div>
            </div>

            <div>
              <div className="muted" style={{ fontSize: '.75rem' }}>Conduct Complained About</div>
              <div style={{ whiteSpace: 'pre-wrap' }}>{selected.conduct_description}</div>
            </div>

            {selected.investigation_report && (
              <div style={{ borderTop: '1px solid var(--cd-gray-200)', paddingTop: 10 }}>
                <div className="muted" style={{ fontSize: '.75rem' }}>
                  Written Investigation Report
                </div>
                <div style={{ whiteSpace: 'pre-wrap' }}>{selected.investigation_report}</div>
              </div>
            )}

            {novOn && selected.nov_issued_at && (
              <div
                style={{
                  background: 'var(--cd-red-50)',
                  border: '1px solid var(--cd-red-200)',
                  borderRadius: 6,
                  padding: 10,
                  fontSize: '.8125rem',
                }}
              >
                <strong>Notice of Violation</strong>
                <div>Issued: {formatDate(selected.nov_issued_at)} by {selected.nov_issuing_official}</div>
                {selected.nov_violation_datetime && <div>Date of Violation: {[formatDateOnly(selected.nov_violation_datetime), formatTime12h(selected.nov_violation_datetime.split('T')[1])].filter(Boolean).join(' at ')}</div>}
                <div>Compliance Deadline: {formatDateOnly(selected.nov_compliance_deadline)}</div>
                {selected.nov_required_action && (
                  <div style={{ marginTop: 4 }}>{selected.nov_required_action}</div>
                )}
              </div>
            )}

            {selected.final_resolution && (
              <div
                style={{
                  background: 'var(--cd-green-50)',
                  border: '1px solid var(--cd-green-200)',
                  borderRadius: 6,
                  padding: 10,
                  fontSize: '.8125rem',
                }}
              >
                <strong>Final Resolution</strong>
                <div style={{ whiteSpace: 'pre-wrap', marginTop: 4 }}>{selected.final_resolution}</div>
              </div>
            )}

            {(selected.documents || []).length > 0 && (
              <div style={{ borderTop: '1px solid var(--cd-gray-200)', paddingTop: 10 }}>
                <div className="muted" style={{ fontSize: '.75rem', marginBottom: 6 }}>
                  Public Documents
                </div>
                <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: 4 }}>
                  {selected.documents.map((d) => (
                    <li key={d.id}>
                      <a
                        href={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {d.filename}
                      <span className="sr-only"> (opens in new tab)</span></a>{' '}
                      <span className="muted" style={{ fontSize: '.75rem' }}>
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
