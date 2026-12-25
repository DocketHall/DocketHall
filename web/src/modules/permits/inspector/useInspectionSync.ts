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

import { useEffect, useEffectEvent } from 'react';
import { isConnectionError } from './storage.js';
import type { LoadedQueue } from './useQueueLoading.js';

export type SyncedQueue = ReturnType<typeof useInspectionSync>;

export function useInspectionSync(state: LoadedQueue) {
  const { photos, scope, drafts, online, syncingRef, setSyncing, queue, draftsRef, me, sendDraft, updateDrafts, uploadPhoto, setSyncErrors, toast, loadQueue } = state;
  const pendingPhotos = photos.filter((p) => p.scope === scope);
  const pendingIds = new Set([...Object.keys(drafts), ...pendingPhotos.map((p) => String(p.inspectionId))]);

  const syncAll = async () => {
    if (!online || syncingRef.current || !pendingIds.size) return;
    syncingRef.current = true;
    setSyncing(true);
    const errors: string[] = [];
    const describe = (inspId: string | number) => {
      const ins = queue.find((i) => String(i.id) === String(inspId));
      return ins ? `${ins.inspection_type} — ${ins.property_address || ins.permit_number}` : `Inspection #${inspId}`;
    };
    let synced = 0;
    try {
      for (const [inspId, draft] of Object.entries(draftsRef.current)) {
        if (draft.owner_user_id != null && me?.id != null && Number(draft.owner_user_id) !== Number(me.id)) continue;
        try {
          if (!draft.inspectionPatched) await sendDraft(inspId, draft);
          synced += 1;
          updateDrafts((latest) => {
            // A newer version saved while this one was being sent still has to go out.
            if (latest[inspId]?.saved_at !== draft.saved_at) return latest;
            if (latest[inspId].photos?.length) latest[inspId] = { ...latest[inspId], inspectionPatched: true };
            else delete latest[inspId];
            return latest;
          });
        } catch (err) {
          errors.push(`${describe(inspId)}: ${isConnectionError(err) ? 'no connection' : (err as Error).message}`);
          if (isConnectionError(err)) throw err;
        }
      }
      for (const photo of pendingPhotos) {
        try {
          await uploadPhoto(photo);
          synced += 1;
        } catch (err) {
          errors.push(`Photo ${photo.name || ''} for ${describe(photo.inspectionId)}: ${isConnectionError(err) ? 'no connection' : (err as Error).message}`);
          if (isConnectionError(err)) throw err;
        }
      }
    } catch { /* connection lost: everything not sent stays on the device */ }
    syncingRef.current = false;
    setSyncing(false);
    setSyncErrors(errors);
    if (synced > 0) {
      toast(`Synced ${synced} saved item(s)`);
      loadQueue();
    }
  };

  // Send what is waiting when the connection returns, not after every save or new syncAll.
  const sendWaiting = useEffectEvent(() => {
    if (online && pendingIds.size > 0) syncAll();
  });
  useEffect(() => {
    sendWaiting();
  }, [online]);

  return { ...state, pendingPhotos, pendingIds, syncAll };
}
