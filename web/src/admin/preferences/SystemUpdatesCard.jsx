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

import React from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import UpdateDetails from './UpdateDetails.jsx';
import { useSystemUpdates } from './useSystemUpdates.js';

export default function SystemUpdatesCard() {
  const { info, loading, triggering, err, state, loadUpdates, startUpgrade } = useSystemUpdates();

  return (
    <div className="card">
      <div className="between u-mb-75 u-wrap-wrap u-gap-50">
        <div>
          <h2 className="u-m-0">System Version &amp; Updates</h2>
          <p className="muted u-m-p25rem-0-0 u-fs-85">
            Check GitHub for newer DocketHall releases without affecting your database or uploaded files.
          </p>
        </div>
        <div className="actions">
          <BusyButton type="button" className="btn sm" busy={loading} onClick={loadUpdates}>
            {loading ? 'Checking…' : 'Check for Updates'}
          </BusyButton>
          {info?.upgrade_supported && (
            <BusyButton
              type="button"
              className="btn sm primary"
              busy={triggering || state === 'queued' || state === 'running'}
              onClick={startUpgrade}
            >
              {state === 'queued' || state === 'running' ? 'Upgrading…' : 'Upgrade Now'}
            </BusyButton>
          )}
        </div>
      </div>

      {err && <div className="error-msg u-mb-75" role="alert">{err}</div>}


      {info && <UpdateDetails info={info} />}
    </div>
  );
}
