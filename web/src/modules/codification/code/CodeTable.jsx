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
      className="code-lib-table-wrap"
      tabIndex={0}
      role="region"
      aria-label={`${name} (scrollable)`}
      style={{ overflowX: 'auto', margin: '0.65rem 0 0.9rem' }}
    >
      <table aria-label={name}
        className="code-lib-table"
        style={{
          width: '100%',
          borderCollapse: 'collapse',
          fontSize: '0.88rem',
          border: '1px solid var(--cd-slate-300)',
          background: 'var(--cd-white)',
        }}
      >
        <thead>
          <tr style={{ background: 'var(--cd-tint)' }}>
            {blk.headers.map((h, hIdx) => (
              <th scope="col"
                key={hIdx}
                style={{
                  textAlign: 'left',
                  padding: '0.55rem 0.7rem',
                  border: '1px solid var(--cd-slate-300)',
                  fontWeight: 700,
                  color: 'var(--cd-slate-900)',
                  verticalAlign: 'bottom',
                }}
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
                  style={{
                    padding: '0.5rem 0.7rem',
                    border: '1px solid var(--cd-slate-300)',
                    verticalAlign: 'top',
                    color: 'var(--cd-slate-800)',
                  }}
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
