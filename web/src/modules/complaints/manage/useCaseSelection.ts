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

import { useCallback, useRef, useState } from 'react';
import type { Complaint } from '../types.js';

/** Show newer server data for the open case. An answer about a case that is no longer open is ignored. */
export type ApplyCase = (updated: Complaint) => void;

/** The open case. Each of its forms keeps its own typing. */
export function useCaseSelection() {
  const [selected, setSelected] = useState<Complaint | null>(null);
  const selectedIdRef = useRef<number | null>(null);

  const applyCase: ApplyCase = useCallback((updated) => {
    if (updated?.id && selectedIdRef.current === updated.id) setSelected(updated);
  }, []);

  return { selected, setSelected, selectedIdRef, applyCase };
}
