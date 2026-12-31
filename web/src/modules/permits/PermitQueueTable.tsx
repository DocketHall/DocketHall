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

import React from 'react';
import LoadError from '../../core/LoadError.jsx';
import type { ShowToast } from '../../core/toast.jsx';
import Tag from '../../core/Tag.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatDate, formatDateOnly } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import Pagination from '../../core/Pagination.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import RowActions from '../../core/RowActions.jsx';
import { permitExpiryInfo } from './MyPermitsPage.jsx';
import { DEADLINE_TONES, openDeadline, timeLeft } from './decisionDeadline.js';
import { UNDECIDED_STATUSES } from './statuses.js';
import { outstandingReviewTags } from './tabs/PermitWorkflowTab.jsx';
import type { PermitSummary, ReviewTag } from './types.js';
import type { PermitDetailOut } from '../../core/apiTypes/index.js';

interface RowProps {
  busy?: boolean;
  setBusy: (busy: boolean) => void;
  setSelectedId: (id: number) => void;
  showToast: ShowToast;
}

function DecideByCell({ p }: { p: PermitSummary }) {
  const deadline = openDeadline(p);
  if (!deadline) return <span className="muted">—</span>;
  const tone = DEADLINE_TONES[deadline.urgency || ''];
  return (
    <>
      <div>{formatDateOnly(deadline.date)}</div>
      {tone && <div className="gap-above-sm"><Tag tone={tone}>{timeLeft(deadline.days)}</Tag></div>}
    </>
  );
}

function PermitQueueRow({ p, busy, setBusy, setSelectedId, showToast }: RowProps & { p: PermitSummary }) {
  return (
    <tr>
      <td>
        <button type="button" className="link-btn" onClick={() => setSelectedId(p.id)}>
          {p.permit_number}
        </button>
      </td>
      <td>
        <div>
          <strong>{p.permit_type_name}</strong>
          {p.permit_kind === 'annual_license' && (
            <> <Tag>Annual License</Tag></>
          )}
        </div>
        <div className="muted small-text">{p.permit_use_name}</div>
      </td>
      <td>{p.applicant_name}</td>
      <td>
        <div>{p.property_address}</div>
        {p.parcel_id && <div className="muted small-text">Parcel: {p.parcel_id}</div>}
      </td>
      <td>
        <StatusBadge kind="permit_status" status={p.status} />
        {p.missing_documents && p.missing_documents.length > 0 && UNDECIDED_STATUSES.includes(p.status) && (
          <div className="gap-above-sm"><Tag tone="warn">Missing: {p.missing_documents.join(', ')}</Tag></div>
        )}
        {outstandingReviewTags(p).map((t: ReviewTag) => (
          <div key={t.id} className="gap-above-sm">
            <Tag tone="info" title={t.stepName}>
              {t.label}
            </Tag>
          </div>
        ))}
        {(() => {
          const exp = permitExpiryInfo(p.expires_at);
          return exp?.tone
            ? <div className="gap-above-sm"><Tag tone={exp.tone}>{exp.label}</Tag></div>
            : null;
        })()}
      </td>
      <td className="muted">{formatDate(p.submitted_at)}</td>
      <td><DecideByCell p={p} /></td>
      <td>
        <RowActions label={`More actions for permit ${p.permit_number}`}>
          <button type="button" className="btn sm primary" aria-label={`Manage permit ${p.permit_number}`} onClick={() => setSelectedId(p.id)}>Manage</button>
          {p.renewable && (
            <BusyButton
              type="button"
              className="btn sm"
              aria-label={`Renew permit ${p.permit_number}`}
              busy={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const renewed = await api<PermitDetailOut>(`/api/permits/${p.id}/renew`, { method: 'POST' });
                  showToast(`Renewal ${renewed.permit_number} created`, 'ok');
                  await refresh('/api/permits');
                  setSelectedId(renewed.id);
                } finally {
                  setBusy(false);
                }
              }}
            >
              Renew
            </BusyButton>
          )}
        </RowActions>
      </td>
    </tr>
  );
}

/** The permit applications, a page at a time. */
interface PermitQueueTableProps extends RowProps {
  loadError?: string | null;
  onRetry: () => unknown;
  loaded?: boolean;
  filtered: PermitSummary[];
  permits: PermitSummary[];
  statusFilter: string;
  setStatusFilter: (status: string) => void;
  search: string;
  pg: {
    pageItems: PermitSummary[];
    page: number;
    totalPages: number;
    totalItems: number;
    pageSize: number;
    setPage: (page: number) => void;
    setPageSize: (size: number) => void;
  };
}

export default function PermitQueueTable({
  loadError, onRetry, loaded, filtered, permits, statusFilter, setStatusFilter, search, pg, busy, setBusy, setSelectedId, showToast,
}: PermitQueueTableProps) {
  return (
    <div className="card">
      {loadError ? (
        <LoadError message={loadError} onRetry={onRetry} />
      ) : !loaded ? (
        <LoadingSkeleton variant="table" label="Loading permits…" />
      ) : !filtered.length ? (
        <EmptyState>
          {statusFilter === 'needs_action' && !search.trim() ? 'No permits need city action.' : 'No matching permit applications.'}
          {statusFilter !== 'all' && permits.length > 0 && (
            <> <button type="button" className="btn sm" onClick={() => setStatusFilter('all')}>Search All Permits</button></>
          )}
        </EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="Permit Applications" className="scroll-x">
        <DataTable aria-label="Permit Applications">
          <thead>
            <tr>
              <th scope="col">Permit #</th>
              <th scope="col">Permit Type / Use</th>
              <th scope="col">Applicant</th>
              <th scope="col">Location / Parcel</th>
              <th scope="col">Status</th>
              <th scope="col">Submitted</th>
              <th scope="col">Decide By</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {pg.pageItems.map(p => (
              <PermitQueueRow key={p.id} p={p} busy={busy} setBusy={setBusy} setSelectedId={setSelectedId} showToast={showToast} />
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
        </>
      )}
    </div>
  );
}
