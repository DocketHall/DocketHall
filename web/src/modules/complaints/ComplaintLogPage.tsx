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

import { useState } from 'react';
import Tag from '../../core/Tag.jsx';
import { useFeature } from '../../core/features.js';
import { api, formatDate, formatSize, formatDateOnly, formatTime } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { pushAppUrl } from '../../core/useUrlTab.js';
import LoadError from '../../core/LoadError.jsx';
import { useDetailFromUrl } from '../../core/useDetailFromUrl.js';
import { useLoadedPages, useSettled } from '../../core/loaded.js';
import { isClosedStatus } from './constants.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { isPdf } from '../../core/isPdf.js';
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import type { Ref } from 'react';
import type { Complaint, ComplaintDocument } from './types.js';
import StatusBadge from '../../core/StatusBadge.jsx';
import { inWords, wordChoices } from '../../core/words.js';
import OpenProblem from '../../core/OpenProblem.jsx';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import type { PublicComplaintLogOut } from '../../core/apiTypes/index.js';

/** The server sends pages of 100. */
const LOG_PAGES = { rowsOf: (log: PublicComplaintLogOut) => log.items, moreAfter: (log: PublicComplaintLogOut) => log.items.length >= 100 };

interface FiltersProps {
  q: string;
  setQ: (q: string) => void;
  statusFilter: string;
  setStatusFilter: (status: string) => void;
}

function LogFilters({ q, setQ, statusFilter, setStatusFilter }: FiltersProps) {
  return (
    <div className="card cluster-tight">
      <input maxLength={SEARCH_LENGTH} aria-label="Search complaint #, property, ordinance, conduct, resolution"
        className="input field-lg"
        placeholder="Search complaint #, property, ordinance, conduct, resolution..."
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <select aria-label="Status Filter"
        className="input fit-width"
        value={statusFilter}
        onChange={(e) => setStatusFilter(e.target.value)}
      >
        <option value="">All Statuses</option>
        {wordChoices('complaint_status').filter((s) => s.value !== 'submitted').map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
      </select>
    </div>
  );
}

interface LogTableProps {
  rows: Complaint[];
  selectedId?: number;
  onSelect: (c: Complaint) => void;
}

function LogTable({ rows, selectedId, onSelect }: LogTableProps) {
  return (
    <div role="region" aria-label="Complaint Log Book (scrollable)" tabIndex={0} className="scroll-x">
    <DataTable aria-label="Complaint Log Book">
      <thead>
        <tr>
          <th scope="col">Complaint #</th>
          <th scope="col">Received</th>
          <th scope="col">Channel</th>
          <th scope="col">Property / Subject</th>
          <th scope="col">Ordinance</th>
          <th scope="col">Status</th>
          <th scope="col">Resolution</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((c) => (
          <tr
            key={c.id}
            onClick={() => onSelect(c)}
            style={{
              cursor: 'pointer',
              borderBottom: '1px solid var(--cd-gray-100)',
              background: selectedId === c.id ? 'var(--cd-blue-50)' : 'transparent',
            }}
          >
            <td className="strong nowrap">
              <button type="button" className="link-btn" data-focus-key={`log-${c.id}`} onClick={(e) => { e.stopPropagation(); e.currentTarget.focus(); onSelect(c); }}>
                {c.complaint_number}
              </button>
            </td>
            <td className="nowrap">
              {formatDate(c.created_at)}
            </td>
            <td>
              <Tag>{c.intake_channel}</Tag>
            </td>
            <td>
              {c.subject_property_address || c.subject_person_name || '—'}
            </td>
            <td>{c.ordinance_section || '—'}</td>
            <td>
              <StatusBadge kind="complaint_status" status={c.status} />
            </td>
            <td className="excerpt">
              {c.final_resolution ? (
                <span>{c.final_resolution.slice(0, 80)}{c.final_resolution.length > 80 ? '…' : ''}</span>
              ) : (
                <span className="muted">{isClosedStatus(c.status) ? 'None recorded' : 'Pending'}</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </DataTable>
    </div>
  );
}

function ViolationNotice({ selected }: { selected: Complaint }) {
  return (
    <div
      className="box-error box-pad small-text"
    >
      <strong>Notice of Violation</strong>
      <div>Issued: {formatDate(selected.nov_issued_at)} by {selected.nov_issuing_official}</div>
      {selected.nov_violation_datetime && <div>Date of Violation: {[formatDateOnly(selected.nov_violation_datetime), formatTime(selected.nov_violation_datetime.split('T')[1])].filter(Boolean).join(', ')}</div>}
      <div>Compliance Deadline: {formatDateOnly(selected.nov_compliance_deadline)}</div>
      {selected.nov_required_action && (
        <div className="gap-above-sm">{selected.nov_required_action}</div>
      )}
    </div>
  );
}

function PublicDocuments({ selected, documents }: { selected: Complaint; documents: ComplaintDocument[] }) {
  return (
    <div className="divided">
      <div className="muted small-text gap-below-sm">
        Public Documents
      </div>
      <ul className="plain-list">
        {documents.map((d) => (
          <li key={d.id}>
            <a
              href={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`}
              target="_blank"
              rel="noreferrer"
            >
              {d.filename}
            <span className="sr-only"> (opens in new tab)</span></a>{' '}
            <span className="muted small-text">
              ({inWords('complaint_document', d.doc_category)}, {formatSize(d.size_bytes)})
            </span>
            {isPdf(d) && (
              <>{' '}<RequestAccessibleVersionButton documentTitle={`${d.filename} (complaint ${selected.complaint_number})`} documentUrl={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`} /></>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

interface CaseDetailProps {
  selected: Complaint;
  headingRef: Ref<HTMLHeadingElement>;
  novOn: boolean;
  onClose: () => void;
}

function CaseDetail({ selected, headingRef, novOn, onClose }: CaseDetailProps) {
  return (
    <div className="card stack">
      <div className="between">
        <h2 ref={headingRef} tabIndex={-1} className="flush">{selected.complaint_number}</h2>
        <button type="button" className="btn sm" onClick={onClose}>
          Close
        </button>
      </div>
      <div><StatusBadge kind="complaint_status" status={selected.status} /></div>

      <div className="list-grid small-text">
        <div><strong>Property / Location:</strong> {selected.subject_property_address || '—'}</div>
        <div><strong>People Involved:</strong> {selected.subject_person_name || '—'}</div>
        <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
        <div><strong>Date Observed:</strong> {selected.date_observed || '—'}</div>
        <div><strong>Assisting Agency:</strong> {selected.assisting_agency || 'City Staff'}</div>
      </div>

      <div>
        <div className="muted small-text">Conduct Complained About</div>
        <div className="keep-lines">{selected.conduct_description}</div>
      </div>

      {selected.investigation_report && (
        <div className="divided">
          <div className="muted small-text">
            Written Investigation Report
          </div>
          <div className="keep-lines">{selected.investigation_report}</div>
        </div>
      )}

      {novOn && selected.nov_issued_at && <ViolationNotice selected={selected} />}

      {selected.final_resolution && (
        <div
          className="box-success box-pad small-text"
        >
          <strong>Final Resolution</strong>
          <div className="keep-lines gap-above-sm">{selected.final_resolution}</div>
        </div>
      )}

      {selected.documents && selected.documents.length > 0 && <PublicDocuments selected={selected} documents={selected.documents} />}
    </div>
  );
}

/** The entries that match a search and a status. */
function useLog(q: string, statusFilter: string) {
  const search = useSettled(q.trim(), 150);
  const params = new URLSearchParams();
  if (search) params.set('q', search);
  if (statusFilter) params.set('status', statusFilter);
  const pages = useLoadedPages(
    `/api/complaints/public-log${params.size ? `?${params}` : ''}`, LOG_PAGES, (at) => api<PublicComplaintLogOut>(at), { keep: true },
  );
  return { ...pages, loading: pages.asking, error: pages.error || pages.moreError };
}

export default function ComplaintLogPage({ initialId = null }: { initialId?: number | string | null }) {
  const novOn = useFeature('complaints', 'nov_enforcement');
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [chosen, setChosen] = useState<Complaint | null>(null);

  const log = useLog(q, statusFilter);
  const items = log.items as Complaint[];
  // As the log has it now; it stays open when a search leaves it out.
  const selected = chosen && (items.find((c) => c.id === chosen.id) ?? chosen);
  const pg = usePagination(items, 25);

  const detailHeadingRef = useViewFocus(selected?.id);
  usePageTitle(selected ? selected.complaint_number : '');

  function selectCase(c: Complaint | null, pushUrl = true) {
    setChosen(c);
    const target = c ? `/app/complaints-log/${c.id}` : '/app/complaints-log';
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
  }

  const opened = useDetailFromUrl({
    initialId,
    selectedId: selected?.id,
    items,
    ready: log.first !== undefined && !log.asking, // an entry that is new in the log is not missing
    onOpen: (c) => selectCase(c, false),
    onClose: () => setChosen(null),
    fetchOne: () => Promise.reject(Object.assign(new Error(), { status: 404 })), // the log has no request for one entry
  });

  return (
    <div className="stack-lg">
      <div>
        <h1 className="flush">Complaint Log Book</h1>
        <p className="muted gap-above-sm flush-bottom">
          Official log of written, anonymous, and investigated oral complaints and their final resolutions.
          Complainant names and confidential data are excluded per applicable public-records law.
        </p>
      </div>

      <OpenProblem opened={opened} what="complaint" hint="It may be older than the entries listed here. Search for its number." />
      <LogFilters q={q} setQ={setQ} statusFilter={statusFilter} setStatusFilter={setStatusFilter} />

      <div className={`split-detail-layout${selected ? '' : ' single'}`}>
        <div className="card scroll-x" role="region" aria-label="Complaint log" tabIndex={0}>
          {log.error && <LoadError message={log.error} onRetry={log.reload} />}
          {log.loading && !items.length ? (
            <LoadingSkeleton variant="table" label="Loading complaint log…" />
          ) : items.length === 0 ? !log.error && (
            <EmptyState>No complaints in the log book match the current filters.</EmptyState>
          ) : (
            <>
            <LogTable rows={pg.pageItems} selectedId={selected?.id} onSelect={selectCase} />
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

        {selected && <CaseDetail selected={selected} headingRef={detailHeadingRef} novOn={novOn} onClose={() => selectCase(null)} />}
      </div>
    </div>
  );
}
