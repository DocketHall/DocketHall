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
import type { ChangeEvent } from 'react';
import type { FieldPhoto } from './storage.js';
import FileInput from '../../../core/FileInput.jsx';
import { counted } from '../../../core/words.js';

export default function FieldPhotos({ busy, handlePhotoCapture, activePhotos, removePhoto }: {
  busy?: boolean; handlePhotoCapture: (e: ChangeEvent<HTMLInputElement>) => void; activePhotos: FieldPhoto[];
  removePhoto: (id: string) => Promise<void>;
}) {
  return (
    <div>
      <h3 className="panel-title">Field Photos (Camera Capture)</h3>
      <FileInput aria-label="Upload field inspection photos"
        kind="permit_document"
        camera
        multiple
        aria-disabled={busy || undefined}
        onChange={(e) => { if (!busy) handlePhotoCapture(e); }}
      />
      {activePhotos.length > 0 && (
        <div className="muted small-text gap-above-sm">
          {counted(activePhotos.length, 'photo')} on this device waiting to upload:
          <ul className="list-grid sublist">
            {activePhotos.map((p) => (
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
