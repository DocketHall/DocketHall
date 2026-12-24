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

/** One change the assistant proposes: what it does, who will see it, and every value in full. */
export function ProposedAction({ action }) {
  const details = Array.isArray(action.details) ? action.details : [];
  return (
    <>
      <div className="svc-prose">
        {(details.length > 0 && action.title) || action.summary}
      </div>
      {action.visibility && <div className="svc-strong">{action.visibility}</div>}
      {details.length > 0 && (
        <details open>
          <summary>Details</summary>
          <dl className="svc-action-details">
            {details.map((d) => (
              <React.Fragment key={d.label}>
                <dt className="svc-strong">{d.label}</dt>
                <dd className="svc-action-value svc-prose">{d.value}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      )}
    </>
  );
}
