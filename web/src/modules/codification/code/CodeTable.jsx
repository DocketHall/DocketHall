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
      className="code-lib-table-wrap u-scroll-x u-m-0p65rem-0-0p9rem"
      tabIndex={0}
      role="region"
      aria-label={`${name} (scrollable)`}
    >
      <table aria-label={name}
        className="code-lib-table u-w-full u-fs-88-2 u-border-1px-solid-slate-300 u-bg-white"
      >
        <thead>
          <tr className="u-bg-tint">
            {blk.headers.map((h, hIdx) => (
              <th scope="col"
                key={hIdx}
                className="u-text-align-left u-p-0p55rem-0p7rem u-border-1px-solid-slate-300 u-fw-700 u-text-slate-900 u-vertical-align-bottom"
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
                  className="u-p-0p5rem-0p7rem u-border-1px-solid-slate-300 u-vertical-align-top u-text-slate-800"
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
