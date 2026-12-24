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

/** An answer to one of a permit type's own questions, in words. Empty when it was not answered. */
export function answerText(field, answer) {
  if (field.type === 'yes_no_explain') {
    const given = { yes: 'Yes', no: 'No' }[answer?.answer] || '';
    return [given, answer?.explanation].filter(Boolean).join('. ');
  }
  if (field.type === 'impervious_table') {
    return Object.entries(answer || {})
      .filter(([, cells]) => ['existing', 'proposed', 'change'].some((col) => cells?.[col]))
      .map(([row, cells]) => `${row}: existing ${cells.existing || '—'}, proposed ${cells.proposed || '—'}, change ${cells.change || '—'} sq ft`)
      .join('\n');
  }
  return answer === undefined || answer === null ? '' : String(answer);
}
