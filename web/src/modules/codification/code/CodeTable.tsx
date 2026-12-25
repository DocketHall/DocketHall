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
import type { CrossRefProps, TableBlock } from '../types.js';

export function CodeTable({ blk, name, sectionMap, currentSectionId, onSelectSection, query }: CrossRefProps & { blk: TableBlock; name: string }) {
  return (
    <div
      className="gap-below gap-above scroll-x"
      tabIndex={0}
      role="region"
      aria-label={`${name} (scrollable)`}
    >
      <table aria-label={name} className="panel">
        <thead>
          <tr>
            {blk.headers.map((h, hIdx) => (
              <th scope="col" key={hIdx}>
                <HighlightText text={h} query={query} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {blk.rows.map((row, rIdx) => (
            <tr key={rIdx}>
              {row.map((cell, cIdx) => (
                <td key={cIdx}>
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
