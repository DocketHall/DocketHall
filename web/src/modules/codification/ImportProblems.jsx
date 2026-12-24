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

/** Lists what an import or bulk action could not do, so a success message never hides it. */
export default function ImportProblems({ failed = [], warnings = [] }) {
  if (!failed.length && !warnings.length) return null;
  return (
    <div role="alert" className="error-msg u-mt-75 u-mb-75 u-maxh-260px u-overflow-y-auto">
      {failed.length > 0 && (
        <>
          <strong>{failed.length} could not be processed:</strong>
          <ul className="u-m-p25rem-0-p5rem u-pl-125">
            {failed.map((f, i) => (
              <li key={i}>{[f.section_number || f.filename || f.url, f.error].filter(Boolean).join(': ')}</li>
            ))}
          </ul>
        </>
      )}
      {warnings.length > 0 && (
        <>
          <strong>Please check:</strong>
          <ul className="u-m-p25rem-0-0 u-pl-125">
            {warnings.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </>
      )}
    </div>
  );
}
