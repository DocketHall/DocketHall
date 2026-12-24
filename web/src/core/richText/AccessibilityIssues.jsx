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

export default function AccessibilityIssues({ issues }) {
  return (
    <div role="status" style={{ color: '#92400e', fontSize: '.82rem', marginTop: issues.length ? '.25rem' : 0 }}>
      {issues.length > 0 && (
        <>
          <strong>Check accessibility ({issues.length})</strong>
          <ul className="u-m-p25rem-0-0 u-pl-100">
            {issues.map((issue) => <li key={issue}>{issue}</li>)}
          </ul>
        </>
      )}
    </div>
  );
}
