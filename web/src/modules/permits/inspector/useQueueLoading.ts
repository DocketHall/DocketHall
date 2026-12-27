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

import { useCallback, useEffect } from 'react';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { readJsonStorage, writeJsonStorage, isConnectionError } from './storage.js';
import type { MapParcel } from '../detailTypes.js';
import type { PhotoQueue } from './useFieldPhotoQueue.js';
import type { InspectionDraft, QueuedInspection } from './storage.js';

export type LoadedQueue = ReturnType<typeof useQueueLoading>;

export function useQueueLoading(state: PhotoQueue) {
  const { setLoading, setQueue, cacheKey, setParcels, parcelsKey, setLoadError, setOnline } = state;
  const loadQueue = useCallback(async () => {
    setLoading(true);
    try {
      const [items, parcelRows] = await Promise.all([
        fetchAllPages('/api/permits/inspections/queue?result=', { firstPageBare: true }),
        api<MapParcel[]>('/api/permits/parcels/map').catch(() => null),
      ]);
      const list = Array.isArray(items) ? items : [];
      setQueue(list);
      writeJsonStorage(cacheKey, list);
      if (Array.isArray(parcelRows)) {
        setParcels(parcelRows);
        writeJsonStorage(parcelsKey, parcelRows);
      }
      setLoadError('');
    } catch (err) {
      setQueue(readJsonStorage<QueuedInspection[]>(cacheKey, []));
      setLoadError(isConnectionError(err)
        ? 'The server cannot be reached. Showing the inspections last saved on this device.'
        : `Inspections could not be refreshed: ${(err as Error).message}`);
    } finally {
      setLoading(false);
    }
  }, [cacheKey, parcelsKey, setLoadError, setLoading, setParcels, setQueue]);

  useEffect(() => { loadQueue(); }, [loadQueue]);

  useEffect(() => {
    const onAiAction = () => loadQueue().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadQueue]);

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
    return api(`/api/permits/${draft.permit_id}/inspections/${inspId}`, { method: 'PATCH', body: JSON.stringify(body), opened: draft.opened });
  }, []);

  return { ...state, loadQueue, sendDraft };
}
