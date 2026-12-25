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

// Document title as "Item — Section — City" (WCAG 2.4.2). The shell owns section and
// base; whichever view is open adds its record or tab name with usePageTitle().
import { useEffect, useRef } from 'react';

let section = '';
let base = '';
const items: { title: string }[] = [];

function apply() {
  if (typeof document === 'undefined') return;
  const item = items.length ? items[items.length - 1].title : '';
  // A tab often shares its menu item's name ("Work Orders"); say it once.
  const parts = [item === section ? '' : item, section, base].filter(Boolean);
  if (parts.length) document.title = parts.join(' — ');
}

/** Called by a page shell (public portal, City Code, staff app). */
export function setSectionTitle(nextSection: string | null | undefined, nextBase?: string | null) {
  section = nextSection || '';
  base = nextBase || '';
  apply();
}

/**
 * Name the open record or tab in the document title; removed again on unmount.
 * @param title Pass a falsy value while nothing is open.
 */
export function usePageTitle(title: string | null | undefined) {
  const entry = useRef({ title: '' });
  useEffect(() => {
    const own = entry.current;
    own.title = title || '';
    if (!own.title) return undefined;
    items.push(own);
    apply();
    return () => {
      const at = items.indexOf(own);
      if (at >= 0) items.splice(at, 1);
      apply();
    };
  }, [title]);
}
