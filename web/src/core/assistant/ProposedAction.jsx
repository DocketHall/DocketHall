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
      <div style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
        {(details.length > 0 && action.title) || action.summary}
      </div>
      {action.visibility && <div style={{ fontWeight: 700 }}>{action.visibility}</div>}
      {details.length > 0 && (
        <details>
          <summary style={{ cursor: 'pointer' }}>Show all details</summary>
          <dl style={{ margin: '.25rem 0 0' }}>
            {details.map((d) => (
              <React.Fragment key={d.label}>
                <dt style={{ fontWeight: 600 }}>{d.label}</dt>
                <dd style={{ margin: '0 0 .25rem', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{d.value}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      )}
    </>
  );
}
