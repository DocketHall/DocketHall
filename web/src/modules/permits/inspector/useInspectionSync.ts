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
import { NotConfirmed } from '../../../core/http.js';
import { isConnectionError } from './storage.js';
import type { InspectionDraft } from './storage.js';
import type { LoadedQueue } from './useQueueLoading.js';
import { counted } from '../../../core/words.js';

export type SyncedQueue = ReturnType<typeof useInspectionSync>;

export function useInspectionSync(state: LoadedQueue) {
  const { photos, scope, drafts, online, syncingRef, setSyncing, queue, draftsRef, me, sendDraft, updateDrafts, uploadPhoto, setSyncErrors, toast, loadQueue } = state;
  const pendingPhotos = photos.filter((p) => p.scope === scope);
  // Sending records the result and emails the applicant, so only visits the inspector submitted go out.
  const finishedIds = Object.keys(drafts).filter((id) => drafts[id].finished);
  const draftIds = new Set(Object.keys(drafts).filter((id) => !drafts[id].finished));
  const pendingIds = new Set([...finishedIds, ...pendingPhotos.map((p) => String(p.inspectionId))]);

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
    const notSent = (what: string, err: unknown) => {
      errors.push(`${what}: ${isConnectionError(err) ? 'no connection' : (err as Error).message}`);
      if (isConnectionError(err)) throw err;
    };
    const sendVisit = async (inspId: string, draft: InspectionDraft) => {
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
        if (!(err instanceof NotConfirmed)) return notSent(describe(inspId), err);
        updateDrafts((latest) => ({ ...latest, [inspId]: { ...latest[inspId], finished: false } }));
        errors.push(`${describe(inspId)}: kept as a draft, because you chose not to go on`);
      }
    };
    const mine = (draft: InspectionDraft) => draft.owner_user_id == null || me?.id == null || Number(draft.owner_user_id) === Number(me.id);
    try {
      for (const [inspId, draft] of Object.entries(draftsRef.current)) {
        if (draft.finished && mine(draft)) await sendVisit(inspId, draft);
      }
      for (const photo of pendingPhotos) {
        try {
          await uploadPhoto(photo);
          synced += 1;
        } catch (err) {
          notSent(`Photo ${photo.name || ''} for ${describe(photo.inspectionId)}`, err);
        }
      }
    } catch { /* connection lost: everything not sent stays on the device */ }
    syncingRef.current = false;
    setSyncing(false);
    setSyncErrors(errors);
    if (synced > 0) {
      toast(`Synced ${counted(synced, 'saved item')}`);
      void loadQueue();
    }
  };

  // Send what is waiting when the connection returns, not after every save or new syncAll.
  const sendWaiting = useEffectEvent(() => {
    if (online && pendingIds.size > 0) void syncAll();
  });
  useEffect(() => {
    sendWaiting();
  }, [online]);

  return { ...state, pendingPhotos, pendingIds, draftIds, syncAll };
}
