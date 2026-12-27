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

/** What a report says when more permits match than it reads. The server decides that: `cut_short`. */
export default function ReportCutShort({ count }: { count: number }) {
  return (
    <p>
      <strong>
        This report stops at {count.toLocaleString('en-US')} permits. Some are missing from the list, its totals and the files.
        Choose a shorter date range.
      </strong>
    </p>
  );
}
