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

export default function FieldPhotos({ busy, handlePhotoCapture, activePhotos, removePhoto }) {
  return (
    <div>
      <h3 style={{ margin: '0 0 .45rem', fontSize: '1rem' }}>Field Photos (Camera Capture)</h3>
      <input aria-label="Upload field inspection photos"
        type="file"
        accept="image/*"
        capture="environment"
        multiple
        aria-disabled={busy || undefined}
        onChange={(e) => { if (!busy) handlePhotoCapture(e); }}
      />
      {activePhotos.length > 0 && (
        <div className="muted" style={{ fontSize: '.85rem', marginTop: '.35rem' }}>
          {activePhotos.length} photo(s) on this device waiting to upload:
          <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
            {activePhotos.map((p) => (
              <li key={p.id}>
                {p.name || 'Photo'}{' '}
                <button
                  type="button"
                  className="link-btn"
                  aria-label={`Remove photo ${p.name || ''}`}
                  onClick={async () => {
                    if (await confirmAction({ message: `Remove ${p.name || 'this photo'}? It has not been uploaded.`, confirmLabel: 'Remove', danger: true })) {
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
