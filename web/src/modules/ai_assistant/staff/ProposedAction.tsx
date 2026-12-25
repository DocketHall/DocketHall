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
import type { PendingAction } from '../types.js';

/** One change the assistant proposes: what it does, who will see it, and every value in full. */
export function ProposedAction({ action }: { action: PendingAction }) {
  const details = Array.isArray(action.details) ? action.details : [];
  return (
    <>
      <div className="wrap-anywhere keep-lines">
        {(details.length > 0 && action.title) || action.summary}
      </div>
      {action.visibility && <div className="strong">{action.visibility}</div>}
      {details.length > 0 && (
        <details open>
          <summary>Details</summary>
          <dl className="gap-above-sm flush-bottom">
            {details.map((d) => (
              <React.Fragment key={d.label}>
                <dt className="strong">{d.label}</dt>
                <dd className="gap-below-sm flush-top wrap-anywhere keep-lines">{d.value}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      )}
    </>
  );
}
