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

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { fieldPhotoStore } from '../../../core/fieldPhotoStore.js';
import { dataUrlToBlob } from './storage.js';
import type { Drafts, FieldPhoto } from './storage.js';
import type { UpdateDrafts } from './useVisitDrafts.js';

/** This inspector's photos on this device that are not uploaded yet. */
export function useFieldPhotoQueue({ scope, latestDrafts, updateDrafts }: {
  scope: string; latestDrafts: () => Drafts; updateDrafts: UpdateDrafts;
}) {
  const [photos, setPhotos] = useState<FieldPhoto[]>([]);
  const uploading = useRef(new Set<string>());

  /** Whether the device could store them. */
  const addPhotos = async (added: FieldPhoto[]) => {
    setPhotos((prev) => [...prev, ...added]);
    try {
      for (const photo of added) await fieldPhotoStore.put(photo);
      return true;
    } catch {
      return false;
    }
  };

  const removePhoto = useCallback(async (id: string) => {
    setPhotos((prev) => prev.filter((p) => p.id !== id));
    await fieldPhotoStore.remove(id).catch(() => {});
  }, []);

  /** Upload one stored photo; it leaves the device only once the server has accepted it. */
  const uploadPhoto = useCallback(async (photo: FieldPhoto) => {
    if (uploading.current.has(photo.id)) return;
    uploading.current.add(photo.id);
    try {
      const fd = new FormData();
      fd.append('file', photo.blob, photo.name || 'field-photo.jpg');
      fd.append('doc_category', 'Inspection Photo');
      fd.append('title', photo.name || 'Field Photo');
      fd.append('inspection_id', String(photo.inspectionId));
      await api(`/api/permits/${photo.permitId}/documents`, { method: 'POST', body: fd });
      await removePhoto(photo.id);
    } finally {
      uploading.current.delete(photo.id);
    }
  }, [removePhoto]);

  // Restore waiting photos, including any that older versions kept inside the drafts.
  useEffect(() => {
    let active = true;
    void (async () => {
      const legacy = Object.entries(latestDrafts()).filter(([, d]) => d.photos?.length);
      for (const [inspId, draft] of legacy) {
        try {
          for (const [i, p] of draft.photos!.entries()) { // only drafts with photos were kept above
            await fieldPhotoStore.put({
              id: `${scope}-${inspId}-${draft.saved_at || ''}-${i}`,
              scope,
              inspectionId: Number(inspId),
              permitId: draft.permit_id,
              name: p.name,
              blob: dataUrlToBlob(p.dataUrl),
              savedAt: draft.saved_at,
            });
          }
          updateDrafts((d) => ({ ...d, [inspId]: { ...d[inspId], photos: [] } }));
        } catch { /* stays in the draft until the photo store works */ }
      }
      const stored = await fieldPhotoStore.list(scope).catch(() => []) as FieldPhoto[]; // this screen wrote them
      if (active) setPhotos((prev) => [...stored, ...prev.filter((p) => !stored.some((q: FieldPhoto) => q.id === p.id))]);
    })();
    return () => { active = false; };
  }, [scope, updateDrafts, latestDrafts]);

  return { photos: photos.filter((p) => p.scope === scope), addPhotos, removePhoto, uploadPhoto };
}
