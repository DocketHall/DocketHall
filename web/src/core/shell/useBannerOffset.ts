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

import { useEffect, useState } from 'react';
import type { RefObject } from 'react';
import { useMediaQuery } from '../useMediaQuery.js';

// The session banners stay in view below the sticky header (WCAG 2.2.1).
export function useBannerOffset({ headerRef, sessionWarnMinutes, sessionExpired }: {
  headerRef: RefObject<HTMLElement | null>; sessionWarnMinutes: number | null; sessionExpired: boolean;
}) {
  const [headerHeight, setHeaderHeight] = useState(0);
  const phone = useMediaQuery('(max-width: 820px)');
  useEffect(() => {
    const el = headerRef.current;
    if (!el) return;
    const sticky = window.getComputedStyle(el).position === 'sticky';
    setHeaderHeight(sticky ? el.offsetHeight : 0);
  }, [headerRef, sessionWarnMinutes, sessionExpired, phone]);

  return headerHeight;
}
