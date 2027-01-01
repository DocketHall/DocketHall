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

import { useState } from 'react';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useViewFocus } from '../../core/useViewFocus.js';

/** The album or photo in the form, as it was when it was opened. It has its own address, `?edit=<kind>-<id>`. */
export function useEditedRow<Row extends { id: number }>(kind: string, rows: Row[]) {
  const [row, open] = useState<Row | null>(null);
  const close = () => open(null);
  const headingRef = useViewFocus(row?.id ?? null);
  useEditAddress(kind, { rows, editingId: row?.id, open, close });
  return { row, open, close, headingRef };
}
