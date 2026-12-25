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

const NEGATIVE_NUMBER = /^-\d+(?:\.\d+)?$/;

/**
 * One quoted CSV cell. Text a spreadsheet would run as a formula gets a leading
 * apostrophe, matching `csv_safe` in api/app/csv_utils.py.
 */
export function csvCell(value: unknown): string {
  // Only a number is safe as it is. A list or an object turns into text that may start like a formula.
  let text = value === null || value === undefined ? '' : String(value);
  if (typeof value !== 'number' && (/^\s/.test(text) || /^\s*[=+\-@]/.test(text)) && !NEGATIVE_NUMBER.test(text)) {
    text = `'${text}`;
  }
  return `"${text.replace(/"/g, '""')}"`;
}

export function toCsv(rows: unknown[][]) {
  return rows.map((row) => row.map(csvCell).join(',')).join('\r\n');
}

/**
 * Offer rows as a CSV download.
 */
export function downloadCsv(filename: string, rows: unknown[][]) {
  const url = URL.createObjectURL(new Blob([toCsv(rows)], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
