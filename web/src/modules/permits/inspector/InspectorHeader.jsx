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

export default function InspectorHeader({ vm }) {
  const { online, pendingIds, syncAll, syncing, loadQueue, loading, loadError, syncErrors } = vm;
  return (
    <>
      <div className="between u-mb-75 u-wrap-wrap u-gap-50">
        <div>
          <h1 className="u-m-0">Field Inspector Mode</h1>
          <p className="muted u-m-p25rem-0-0">
            Mobile-friendly queue with one-tap checklists, camera photos, signature capture, and offline draft sync.
          </p>
        </div>
        <div className="actions u-wrap-wrap">
          <span className={`badge ${online ? 'final' : 'disabled'}`}>
            {online ? 'Online' : 'Offline Mode'}
          </span>
          {pendingIds.size > 0 && (
            <BusyButton type="button" className="btn sm primary" onClick={syncAll} unavailable={!online || syncing}>
              {syncing ? 'Syncing…' : `Sync ${pendingIds.size} Draft(s)`}
            </BusyButton>
          )}
          <BusyButton type="button" className="btn sm" onClick={loadQueue} busy={loading}>Refresh</BusyButton>
        </div>
      </div>

      {loadError && (
        <div className="error-msg u-mb-75" role="alert">
          {loadError}{' '}
          <BusyButton type="button" className="btn sm" onClick={loadQueue} busy={loading}>Try Again</BusyButton>
        </div>
      )}
      {syncErrors.length > 0 && (
        <div className="error-msg u-mb-75" role="alert">
          <strong>Not synced yet (kept on this device):</strong>
          <ul className="u-m-p25rem-0-0 u-pl-125">
            {syncErrors.map((msg, i) => <li key={i}>{msg}</li>)}
          </ul>
        </div>
      )}
    </>
  );
}
