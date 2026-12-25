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

import React, { useLayoutEffect, useRef } from 'react';
import type { ComponentPropsWithoutRef } from 'react';

/** Copy each column's heading onto its cells, so a row can be shown as a labelled card. */
function labelCells(table: HTMLTableElement) {
  const headings = [...table.querySelectorAll(':scope > thead > tr:last-child > th')]
    .map((th) => (th.textContent ?? '').replace(/[▲▼▾▸↑↓]/g, '').trim());
  for (const row of table.querySelectorAll<HTMLTableRowElement>(':scope > tbody > tr')) {
    let col = 0;
    for (const cell of row.cells) {
      const label = cell.colSpan > 1 ? '' : headings[col] || '';
      if (label) cell.setAttribute('data-label', label);
      else cell.removeAttribute('data-label');
      col += cell.colSpan || 1;
    }
  }
}

/**
 * A list table that turns each row into a labelled card on narrow screens.
 * Use a plain <table> for grids that must stay grids (spreadsheets, comparisons).
 */
export default function DataTable({ className = '', children, ...rest }: ComponentPropsWithoutRef<'table'>) {
  const ref = useRef<HTMLTableElement>(null);
  useLayoutEffect(() => {
    const table = ref.current;
    if (!table) return undefined;
    labelCells(table);
    // Rows can change without this component rendering again (pagination, inline edits).
    const observer = new MutationObserver(() => labelCells(table));
    observer.observe(table, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, []);
  return (
    <table ref={ref} className={`responsive-cards${className ? ` ${className}` : ''}`} {...rest}>
      {children}
    </table>
  );
}
