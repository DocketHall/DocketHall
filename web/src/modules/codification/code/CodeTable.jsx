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
import { HighlightText } from './HighlightText.jsx';
import { LinkedCodeBody } from './LinkedCodeBody.jsx';

export function CodeTable({ blk, name, sectionMap, currentSectionId, onSelectSection, query }) {
  return (
    <div
      className="code-lib-table-wrap gap-below gap-above scroll-x"
      tabIndex={0}
      role="region"
      aria-label={`${name} (scrollable)`}
    >
      <table aria-label={name}
        className="code-lib-table cod-code-table panel"
      >
        <thead>
          <tr className="cod-table-head">
            {blk.headers.map((h, hIdx) => (
              <th scope="col"
                key={hIdx}
                className="cod-head-cell"
              >
                <HighlightText text={h} query={query} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {blk.rows.map((row, rIdx) => (
            <tr
              key={rIdx}
              style={{ background: rIdx % 2 === 1 ? 'var(--cd-slate-50)' : 'var(--cd-white)' }}
            >
              {row.map((cell, cIdx) => (
                <td
                  key={cIdx}
                  className="cod-cell"
                >
                  <LinkedCodeBody
                    text={cell}
                    sectionMap={sectionMap}
                    currentSectionId={currentSectionId}
                    onSelectSection={onSelectSection}
                    query={query}
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
