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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLoad } from '../../core/useLoad.js';
import { useAssistantChanges } from '../../core/assistantChanges.js';
import { api } from '../../core/api.js';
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
import type { Parcel, ScheduledInspection } from './types.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import type { ParcelOut, PermitDetailOut, PermitInspectionOut } from '../../core/apiTypes/index.js';

interface PermitsReviewPageProps {
  me?: Me | null;
  modulesMeta?: { id: string; features?: { inspections?: boolean } | null }[];
  onNavigate: (to: string) => void;
  initialId?: number | null;
}

export default function PermitsReviewPage({ me = null, modulesMeta = [], onNavigate, initialId = null }: PermitsReviewPageProps) {
  const keepRef = useKeepFocus();
  const [parcelError, setParcelError] = useState<unknown>(null);
  const permitsMod = Array.isArray(modulesMeta) ? modulesMeta.find((m) => m.id === 'permits') : null;
  const inspectionsEnabled = permitsMod?.features ? permitsMod.features.inspections !== false : true;
  const [permits, setPermits] = useState<PermitDetail[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const parcelSeqRef = useRef(0);
  const [selectedId, setSelectedId] = useUrlItemId('permits-review', initialId);
  const [statusFilter, setStatusFilter] = useState('needs_action');
  const [search, setSearch] = useState('');
  const [showParcels, setShowParcels] = useState(false);
  const [showInspQueue, setShowInspQueue] = useState(false);
  const [inspQueue, setInspQueue] = useState<ScheduledInspection[] | null>(null); // null until read
  const [parcels, setParcels] = useState<Parcel[] | null>(null); // null until read
  const [parcelQuery, setParcelQuery] = useState('');
  const [newParcel, setNewParcel] = useState(EMPTY_PARCEL);
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    try {
      const list = await fetchAllPages<PermitDetailOut>('/api/permits', { firstPageBare: true });
      setPermits(Array.isArray(list) ? list : []);
      setLoaded(true);
      setLoadError('');
    } catch (err) {
      setLoadError((err as Error).message || 'Permits could not be loaded.');
    }
  }, []);

  const readParcels = useCallback(async () => {
    if (!showParcels) return;
    const seq = ++parcelSeqRef.current;
    const list = await api<ParcelOut[]>(`/api/permits/parcels?q=${encodeURIComponent(parcelQuery)}`);
    if (seq === parcelSeqRef.current) setParcels(Array.isArray(list) ? list : []);
  }, [showParcels, parcelQuery]);
  const { loadError: parcelsError, reload: loadParcels } = useLoad(readParcels, 'Saved parcels could not be loaded.');

  const readQueue = useCallback(async () => {
    if (!showInspQueue) return;
    const rows = await fetchAllPages<PermitInspectionOut>('/api/permits/inspections/queue?result=scheduled', { firstPageBare: true });
    setInspQueue(Array.isArray(rows) ? rows : []);
  }, [showInspQueue]);
  const { loadError: queueError, reload: loadQueue } = useLoad(readQueue, 'Scheduled inspections could not be loaded.');

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useAssistantChanges(loadAll);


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
          onUpdated={(updated) => setPermits(prev => prev.map(x => (x.id === updated.id ? updated : x)))}
          onDeleted={(gone) => {
            setSelectedId(null, { guard: false });
            setPermits(prev => prev.filter(x => x.id !== gone.id));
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
      {showInspQueue && <DailyInspectionQueue inspQueue={inspQueue} loadError={queueError} onRetry={loadQueue} onOpen={setSelectedId} />}

      {showParcels && (
        <ParcelDirectory
          newParcel={newParcel} setNewParcel={setNewParcel} busy={busy} setBusy={setBusy} parcelError={parcelError} setParcelError={setParcelError}
          parcels={parcels} parcelQuery={parcelQuery} setParcelQuery={setParcelQuery} loadParcels={loadParcels} loadError={parcelsError}
        />
      )}

      <PermitQueueFilters
        search={search} setSearch={setSearch} statusFilter={statusFilter} setStatusFilter={setStatusFilter} me={me}
        loaded={loaded} searched={searchPermits(permits, search)} filtered={filtered} feeTotals={feeTotals} exportUrl={exportUrl}
      />

      <PermitQueueTable
        loadError={loadError} loadAll={loadAll} loaded={loaded} filtered={filtered} permits={permits} statusFilter={statusFilter}
        setStatusFilter={setStatusFilter} search={search} pg={pg} busy={busy} setBusy={setBusy} setSelectedId={setSelectedId} showToast={showToast}
      />
    </section>
  );
}
