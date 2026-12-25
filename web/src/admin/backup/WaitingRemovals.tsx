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
import { formatDate } from '../../core/api.js';
import type { WaitingRemoval } from './types.js';

/** Files whose records are gone but that storage would not delete. */
export default function WaitingRemovals({ waiting }: { waiting: WaitingRemoval[] }) {
  if (!waiting.length) return null;
  return (
    <div className="card">
      <h2 className="flush">Files Waiting to Be Deleted</h2>
      <p className="muted">
        These files should have been deleted, but are still stored. DocketHall keeps trying, waiting longer after each
        failure. If a file stays here for more than a day, have your server administrator check the storage.
      </p>
      <ul>
        {waiting.map((file) => (
          <li key={file.key}>
            <code>{file.key}</code>
            <span className="hint-label">
              Since {formatDate(file.queued_at)}. Last error: {file.last_error}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
