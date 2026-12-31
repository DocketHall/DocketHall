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

import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { announce } from '../../../core/announce.js';
import { useToast } from '../../../core/toast.jsx';
import { dataUrlToBlob, downscaleImageFile, isConnectionError } from './storage.js';
import type { FieldPhoto, QueuedInspection } from './storage.js';
import FileInput from '../../../core/FileInput.jsx';
import { counted } from '../../../core/words.js';

export default function FieldPhotos({ ins, scope, online, busy, photos, addPhotos, removePhoto, uploadPhoto, onBusy, onError }: {
  ins: QueuedInspection; scope: string; online: boolean; busy: boolean;
  /** Those of this visit that are not uploaded yet. */
  photos: FieldPhoto[];
  addPhotos: (added: FieldPhoto[]) => Promise<boolean>; removePhoto: (id: string) => Promise<void>; uploadPhoto: (photo: FieldPhoto) => Promise<void>;
  onBusy: (busy: boolean) => void; onError: (error: string) => void;
}) {
  const toast = useToast();

  async function capture(input: HTMLInputElement) {
    const files = Array.from(input.files || []);
    if (!files.length) return;
    onError('');
    onBusy(true);
    try {
      const added: FieldPhoto[] = [];
      for (const f of files) {
        added.push({
          id: `${scope}-${Date.now()}-${Math.random().toString(36).slice(2)}`,
          scope,
          inspectionId: ins.id,
          permitId: ins.permit_id,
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
      if (failure) onError(failure);
      if (waiting > 0 && !stored) {
        onError('This device could not store the photos. Keep this page open until they have been uploaded.');
      } else if (waiting > 0 && !failure) {
        toast(`Saved ${counted(waiting, 'photo')} on this device for upload`);
      }
    } catch (err) {
      onError((err as Error).message || 'The photo could not be read');
    } finally {
      onBusy(false);
      input.value = '';
    }
  }

  return (
    <div>
      <h3 className="panel-title">Field Photos (Camera Capture)</h3>
      <FileInput aria-label="Upload field inspection photos"
        kind="permit_document"
        camera
        multiple
        aria-disabled={busy || undefined}
        onChange={(e) => { if (!busy) void capture(e.target); }}
      />
      {photos.length > 0 && (
        <div className="muted small-text gap-above-sm">
          {counted(photos.length, 'photo')} on this device waiting to upload:
          <ul className="list-grid sublist">
            {photos.map((p) => (
              <li key={p.id}>
                {p.name || 'Photo'}{' '}
                <button
                  type="button"
                  className="link-btn"
                  aria-label={`Remove photo ${p.name || ''}`}
                  onClick={async () => {
                    if (await confirmAction({ title: `Remove ${p.name || 'this photo'}?`, message: 'It has not been uploaded, so it is lost.', confirmLabel: 'Remove', danger: true })) {
                      await removePhoto(p.id);
                      announce(`${p.name || 'Photo'} removed`);
                    }
                  }}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
