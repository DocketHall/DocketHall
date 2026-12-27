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

import { NotConfirmed, validationError } from '../../../core/http.js';
import { needsReason } from '../tabs/visitReason.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { downscaleImageFile, isConnectionError, dataUrlToBlob } from './storage.js';
import type { ChangeEvent } from 'react';
import type { ActiveInspection } from './useActiveInspection.js';
import type { FieldPhoto, InspectionDraft } from './storage.js';
import { counted } from '../../../core/words.js';

export type InspectorView = ReturnType<typeof useInspectionActions>;

export function useInspectionActions(state: ActiveInspection) {
  const { activeIns, setFormError, setBusy, scope, addPhotos, online, uploadPhoto, toast, me, checklist, notes, signedBy, signatureData, result, updateDrafts, busy, sendDraft, pendingPhotos, setSyncErrors, loadQueue, setSelectedId, noteDraftKept, tab, opened } = state;
  async function handlePhotoCapture(e: ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    const files = Array.from(input.files || []);
    if (!files.length || !activeIns) return;
    setFormError('');
    setBusy(true);
    try {
      const added: FieldPhoto[] = [];
      for (const f of files) {
        added.push({
          id: `${scope}-${Date.now()}-${Math.random().toString(36).slice(2)}`,
          scope,
          inspectionId: activeIns.id,
          permitId: activeIns.permit_id,
          name: f.name,
          blob: dataUrlToBlob(await downscaleImageFile(f)),
          savedAt: new Date().toISOString(),
        });
      }
      const stored = await addPhotos(added);
      let uploaded = 0;
      let failure = '';
      if (online) {
        for (const photo of added) {
          try {
            await uploadPhoto(photo);
            uploaded += 1;
          } catch (err) {
            if (isConnectionError(err)) break;
            failure = `${photo.name || 'Photo'} was not accepted: ${(err as Error).message}`;
          }
        }
      }
      const waiting = added.length - uploaded;
      if (uploaded > 0) toast(`Uploaded ${counted(uploaded, 'inspection photo')}`);
      if (failure) setFormError(failure);
      if (waiting > 0 && !stored) {
        setFormError('This device could not store the photos. Keep this page open until they have been uploaded.');
      } else if (waiting > 0 && !failure) {
        toast(`Saved ${counted(waiting, 'photo')} on this device for upload`);
      }
    } catch (err) {
      setFormError((err as Error).message || 'The photo could not be read');
    } finally {
      setBusy(false);
      input.value = '';
    }
  }

  /** The result plus whatever differs from the inspection as loaded. */
  function buildDraft(finished: boolean) {
    // Only called with an inspection open.
    const ins = activeIns!;
    const draft: InspectionDraft = {
      owner_user_id: me?.id ?? null,
      permit_id: ins.permit_id,
      finished,
      result,
      saved_at: new Date().toISOString(),
      opened,
    };
    if (JSON.stringify(checklist) !== JSON.stringify(ins.checklist || [])) draft.checklist = checklist;
    if (notes !== (ins.notes || '')) draft.notes = notes;
    if (signedBy !== (ins.signed_by || '')) draft.signed_by = signedBy;
    if (signatureData !== (ins.signature_data || '')) draft.signature_data = signatureData;
    return draft;
  }

  /** Keeps the visit on this device: a draft to go on with, or a finished visit that is sent once there is a connection. */
  function keepOnDevice(finished: boolean) {
    if (!activeIns) return;
    const inspId = String(activeIns.id);
    const draft = buildDraft(finished);
    const ok = updateDrafts((latest) => {
      const waiting = latest[inspId]?.photos;
      return { ...latest, [inspId]: waiting?.length ? { ...draft, photos: waiting } : draft };
    });
    if (!ok) {
      setFormError('This device\'s storage is full, so the visit was not saved. Keep this page open and submit when you have a connection.');
      return;
    }
    noteDraftKept();
    toast(finished
      ? 'Saved on this device. It is sent when you are back online.'
      : 'Draft saved on this device. It is not sent until you submit the result.');
  }

  async function submitInspection() {
    if (!activeIns || busy) return;
    if (result === 'scheduled') {
      setFormError(validationError([{ loc: ['body', 'result'], msg: 'Choose the result before you submit. To finish later, save a draft.' }]));
      return;
    }
    if (needsReason(result, checklist, notes)) {
      setFormError(validationError([{ loc: ['body', 'notes'], msg: 'Write in the notes what must be corrected, or mark the checklist items that failed.' }]));
      return;
    }
    setFormError('');
    if (!online) {
      keepOnDevice(true);
      return;
    }
    setBusy(true);
    try {
      await sendDraft(activeIns.id, buildDraft(true));
      updateDrafts((latest) => {
        const key = String(activeIns.id);
        if (latest[key]?.photos?.length) latest[key] = { ...latest[key], inspectionPatched: true };
        else delete latest[key];
        return latest;
      });
    } catch (err) {
      if (isConnectionError(err)) keepOnDevice(true);
      else if (!(err instanceof NotConfirmed)) setFormError(`Inspection not saved: ${(err as Error).message}`);
      setBusy(false);
      return;
    }
    let photoError = '';
    for (const photo of pendingPhotos.filter((p) => p.inspectionId === activeIns.id)) {
      try {
        await uploadPhoto(photo);
      } catch (err) {
        photoError = isConnectionError(err) ? 'no connection' : (err as Error).message;
        break;
      }
    }
    toast(`Inspection marked ${result}`);
    setSyncErrors(photoError ? [`Photos for ${activeIns.inspection_type} are still on this device: ${photoError}`] : []);
    await loadQueue();
    setSelectedId(null, { guard: false });
    setBusy(false);
  }

  const titles: Record<string, string> = { today: 'Today', mine: 'My Inspections', scheduled: 'Scheduled', map: 'Map', completed: 'Completed', cancelled: 'Cancelled' };
  usePageTitle(activeIns
    ? `${activeIns.inspection_type}: ${activeIns.property_address || activeIns.permit_number}`
    : titles[tab]);

  const activePhotos = activeIns ? pendingPhotos.filter((p) => p.inspectionId === activeIns.id) : [];

  return { ...state, activePhotos, handlePhotoCapture, keepOnDevice, submitInspection };
}
