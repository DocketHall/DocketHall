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

import BusyButton from '../../../core/BusyButton.jsx';
import LoadError from '../../../core/LoadError.jsx';
import Tag from '../../../core/Tag.jsx';
import { loadQueue } from './useQueueLoading.js';
import { counted } from '../../../core/words.js';

export default function InspectorHeader({ online, waiting, syncing, syncAll, syncErrors, loading, loadError }: {
  online: boolean;
  /** How many visits have something to send. */
  waiting: number;
  syncing: boolean; syncAll: () => Promise<void>; syncErrors: string[]; loading: boolean; loadError: string;
}) {
  return (
    <>
      <div className="between wraps-head">
        <div>
          <h1 className="flush">Field Inspector Mode</h1>
          <p className="muted subtitle">
            Mobile-friendly queue with one-tap checklists, camera photos, signature capture, and saving without a connection.
          </p>
        </div>
        <div className="actions">
          <Tag tone={online ? 'ok' : 'danger'}>
            {online ? 'Online' : 'Offline Mode'}
          </Tag>
          {waiting > 0 && (
            <BusyButton type="button" className="btn sm primary" onClick={syncAll} unavailable={!online || syncing}>
              {syncing ? 'Syncing…' : `Sync ${counted(waiting, 'Saved Visit')}`}
            </BusyButton>
          )}
          <BusyButton type="button" className="btn sm" onClick={loadQueue} busy={loading}>Refresh</BusyButton>
        </div>
      </div>

      {loadError && (
        <LoadError message={loadError} onRetry={loadQueue} busy={loading} />
      )}
      {syncErrors.length > 0 && (
        <div className="error-msg gap-below" role="alert">
          <strong>Not synced yet (kept on this device):</strong>
          <ul className="list-grid sublist">
            {syncErrors.map((msg, i) => <li key={i}>{msg}</li>)}
          </ul>
        </div>
      )}
    </>
  );
}
