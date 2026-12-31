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

import React, { useMemo, useState } from 'react';
import { listOf, useLoaded, useSettled } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlItemId } from '../../core/useUrlTab.js';
import { usePagination } from '../../core/Pagination.jsx';
import PermitDetailWorkspace from './PermitDetailWorkspace.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from '../../core/useResultAnnouncement.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import DailyInspectionQueue from './DailyInspectionQueue.jsx';
import ParcelDirectory, { EMPTY_PARCEL } from './ParcelDirectory.jsx';
import PermitQueueFilters from './PermitQueueFilters.jsx';
import PermitQueueTable from './PermitQueueTable.jsx';
import { filterPermits, permitFeeTotals, searchPermits } from './permitQueueFilter.js';
import type { Me, PermitDetail } from './detailTypes.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import type { ParcelOut, PermitDetailOut, PermitInspectionOut } from '../../core/apiTypes/index.js';

interface PermitsReviewPageProps {
  me?: Me | null;
  modulesMeta?: { id: string; features?: { inspections?: boolean } | null }[];
  onNavigate: (to: string) => void;
  initialId?: number | null;
}

const loadList = <Row,>(address: string) => fetchAllPages<Row>(address, { firstPageBare: true });

/** What the two panels above the list show, each asked for while it is open. */
function usePanels(showInspQueue: boolean, showParcels: boolean, parcelQuery: string) {
  const visits = useLoaded<PermitInspectionOut[]>(
    'rows', showInspQueue ? '/api/permits/inspections/queue?result=scheduled' : null, loadList<PermitInspectionOut>, { fallback: 'Scheduled inspections could not be loaded.' },
  );
  const wanted = useSettled(parcelQuery.trim(), 200);
  const parcels = useApi<ParcelOut[]>(
    showParcels ? `/api/permits/parcels?q=${encodeURIComponent(wanted)}` : null, { keep: true, fallback: 'Saved parcels could not be loaded.' },
  );
  return { visits, parcels };
}

export default function PermitsReviewPage({ me = null, modulesMeta = [], onNavigate, initialId = null }: PermitsReviewPageProps) {
  const keepRef = useKeepFocus();
  const [parcelError, setParcelError] = useState<unknown>(null);
  const permitsMod = Array.isArray(modulesMeta) ? modulesMeta.find((m) => m.id === 'permits') : null;
  const inspectionsEnabled = permitsMod?.features ? permitsMod.features.inspections !== false : true;
  const queue = useLoaded<PermitDetail[]>('rows', '/api/permits', loadList<PermitDetailOut>, { fallback: 'Permits could not be loaded.' });
  const { error: loadError } = queue;
  const loaded = Boolean(queue.data);
  const permits = listOf(queue.data);
  const [busy, setBusy] = useState(false);
  const [selectedId, setSelectedId] = useUrlItemId('permits-review', initialId);
  const [statusFilter, setStatusFilter] = useState('needs_action');
  const [search, setSearch] = useState('');
  const [showParcels, setShowParcels] = useState(false);
  const [showInspQueue, setShowInspQueue] = useState(false);
  const [parcelQuery, setParcelQuery] = useState('');
  const { visits, parcels } = usePanels(showInspQueue, showParcels, parcelQuery);
  const [newParcel, setNewParcel] = useState(EMPTY_PARCEL);
  const showToast = useToast();

  const filtered = useMemo(() => filterPermits(permits, statusFilter, search, me), [permits, statusFilter, search, me]);
  const pg = usePagination(filtered, 25);

  const feeTotals = useMemo(() => permitFeeTotals(filtered), [filtered]);

  const exportUrl = `/api/permits/export.csv?status=${encodeURIComponent(statusFilter)}&q=${encodeURIComponent(search.trim())}`;

  const selectedPermit = useMemo(
    () => permits.find(p => p.id === selectedId) || null,
    [permits, selectedId],
  );
  // Silent while a permit is open: there is no list to count.
  useResultAnnouncement(`${statusFilter}|${search}`, loaded && !selectedPermit ? countFound(filtered.length, 'permit') : null);
  // Returns focus to the row that was opened when the detail view closes.
  useViewFocus(selectedPermit?.id);

  if (selectedPermit) {
    return (
      <section ref={keepRef} id="section-permits-review">
        <PermitDetailWorkspace
          permit={selectedPermit}
          me={me}
          isManager
          inspectionsEnabled={inspectionsEnabled}
          onUpdated={(updated) => queue.change((list) => list.map(x => (x.id === updated.id ? updated : x)))}
          onDeleted={(gone) => {
            setSelectedId(null, { guard: false });
            queue.change((list) => list.filter(x => x.id !== gone.id));
          }}
          onBack={() => setSelectedId(null)}
        />
      </section>
    );
  }

  return (
    <section ref={keepRef} id="section-permits-review">
      <div className="between gap-below">
        <h1 className="flush">Permit Review Queue</h1>
        <div className="actions">
          {inspectionsEnabled && (
            <button type="button" className="btn sm" aria-expanded={showInspQueue} onClick={() => setShowInspQueue(v => !v)}>
              {showInspQueue ? 'Hide Inspection Queue' : 'Daily Inspection Queue'}
            </button>
          )}
          <button type="button" className="btn sm" aria-expanded={showParcels} onClick={() => setShowParcels(v => !v)}>
            {showParcels ? 'Hide Parcel Directory' : 'Parcel Directory'}
          </button>
          <button type="button" className="btn sm primary" onClick={() => onNavigate('#permits-review/new')}>
            + Add Permit
          </button>
        </div>
      </div>

      {loaded && !loadError && Boolean(selectedId) && <NotFoundNote what="permit" />}
      {showInspQueue && <DailyInspectionQueue inspQueue={visits.data} loadError={visits.error} onRetry={visits.reload} onOpen={setSelectedId} />}

      {showParcels && (
        <ParcelDirectory
          newParcel={newParcel} setNewParcel={setNewParcel} busy={busy} setBusy={setBusy} parcelError={parcelError} setParcelError={setParcelError}
          parcels={parcels.data} parcelQuery={parcelQuery} setParcelQuery={setParcelQuery} onRetry={parcels.reload} loadError={parcels.error}
        />
      )}

      <PermitQueueFilters
        search={search} setSearch={setSearch} statusFilter={statusFilter} setStatusFilter={setStatusFilter} me={me}
        loaded={loaded} searched={searchPermits(permits, search)} filtered={filtered} feeTotals={feeTotals} exportUrl={exportUrl}
      />

      <PermitQueueTable
        loadError={loadError} onRetry={queue.reload} loaded={loaded} filtered={filtered} permits={permits} statusFilter={statusFilter}
        setStatusFilter={setStatusFilter} search={search} pg={pg} busy={busy} setBusy={setBusy} setSelectedId={setSelectedId} showToast={showToast}
      />
    </section>
  );
}
