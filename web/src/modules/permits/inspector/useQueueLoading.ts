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

import { useCallback, useEffect, useMemo } from 'react';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { refresh, useLoaded, type Loaded } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { readJsonStorage, writeJsonStorage, isConnectionError } from './storage.js';
import type { PhotoQueue } from './useFieldPhotoQueue.js';
import type { InspectionDraft } from './storage.js';
import type { MapParcelOut, PermitDetailOut, PermitInspectionOut } from '../../../core/apiTypes/index.js';

export type LoadedQueue = ReturnType<typeof useQueueLoading>;

const loadVisits = (address: string) => fetchAllPages<PermitInspectionOut>(address, { firstPageBare: true });

/** Each answer is copied to this device, and the copy is shown until the server has answered. */
function useDeviceCopy<Row>(key: string, { data }: Loaded<Row[]>): Row[] {
  const copy = useMemo(() => readJsonStorage<Row[]>(key, []), [key]);
  useEffect(() => { if (data) writeJsonStorage(key, data); }, [key, data]);
  return data ?? copy;
}

const loadQueue = () => refresh('/api/permits/inspections/queue', '/api/permits/parcels/map');

export function useQueueLoading(state: PhotoQueue) {
  const { cacheKey, parcelsKey, setOnline } = state;
  const asked = useLoaded<PermitInspectionOut[]>('rows', '/api/permits/inspections/queue?result=', loadVisits);
  const queue = useDeviceCopy(cacheKey, asked);
  const parcels = useDeviceCopy(parcelsKey, useApi<MapParcelOut[]>('/api/permits/parcels/map')); // the map has the copy, so a failure is not told
  let loadError = '';
  if (asked.failure) {
    loadError = isConnectionError(asked.failure)
      ? 'The server cannot be reached. Showing the inspections last saved on this device.'
      : `Inspections could not be refreshed: ${asked.error}`;
  }

  useEffect(() => {
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [setOnline]);

  const sendDraft = useCallback((inspId: string | number, draft: InspectionDraft) => {
    const body: Record<string, unknown> = {};
    for (const key of ['checklist', 'result', 'notes', 'signed_by', 'signature_data'] as const) {
      if (draft[key] !== undefined) body[key] = draft[key];
    }
    return api<PermitDetailOut>(`/api/permits/${draft.permit_id}/inspections/${inspId}`, { method: 'PATCH', body: JSON.stringify(body), opened: draft.opened });
  }, []);

  return { ...state, queue, parcels, loading: asked.asking, loadError, loadQueue, sendDraft };
}
