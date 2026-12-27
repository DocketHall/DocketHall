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

import { useEffect, useRef } from 'react';
import { announce } from './announce.js';
import { counted } from './words.js';

/**
 * Speak a result count after the visitor changes a search or filter (WCAG 4.1.3).
 * The first load says nothing.
 *
 * @param filterKey Everything the visitor can change, joined together.
 * @param message The result text, or null while it is loading.
 */
export function useResultAnnouncement(filterKey: string, message: string | null | undefined) {
  const initialKey = useRef(filterKey);
  const changed = useRef(false);
  useEffect(() => {
    if (filterKey !== initialKey.current) changed.current = true;
    if (!changed.current) return;
    // The delay outlasts the search debounce, so typing is not read letter by letter.
    announce(message || '', { delay: 600, topic: 'results' });
  }, [filterKey, message]);
}

/** "1 meeting found", "3 meetings found". */
export function countFound(n: number, one: string, many?: string) {
  return `${counted(n, one, many)} found`;
}
