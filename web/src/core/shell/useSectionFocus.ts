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
import type { RefObject } from 'react';
import { announce } from '../announce.js';

export function useSectionFocus({ hash, activeSection, sectionTitle, mainRef }: {
  hash: string; activeSection: string | null | undefined; sectionTitle: string; mainRef: RefObject<HTMLElement | null>;
}) {
  const hasNavigatedRef = useRef(false);
  const lastSectionRef = useRef('');

  // Only a change of section moves focus: a tab switch, a module toggle or a new city
  // title must not take keyboard users away from the control they are using. The member
  // contractor route shares a section with My Account but is its own menu entry.
  const sectionKey = hash.split('?')[0] === 'my-account/contractor' ? 'my-account/contractor' : activeSection;
  const sectionLabelRef = useRef('');
  useEffect(() => { sectionLabelRef.current = sectionTitle; });
  useEffect(() => {
    if (!sectionKey) return;
    if (hasNavigatedRef.current && lastSectionRef.current !== sectionKey) {
      announce(`Navigated to ${sectionLabelRef.current}`);
      const activeEl = document.activeElement;
      const isInMainTablist = Boolean(
        activeEl && mainRef.current?.contains(activeEl) && activeEl.closest?.('[role="tablist"]'),
      );
      if (!isInMainTablist) mainRef.current?.focus?.();
    }
    hasNavigatedRef.current = true;
    lastSectionRef.current = sectionKey;
  }, [sectionKey, mainRef]);
}
