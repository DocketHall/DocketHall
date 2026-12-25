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
import { focusElement } from './useViewFocus.js';

/**
 * When the focused control is removed by its own action (a deleted row, a button that no
 * longer applies), move focus to the nearest surviving section heading instead of letting it
 * fall to <body> (WCAG 2.4.3). Returns a ref for the page or panel wrapper.
 */
export function useKeepFocus() {
  const [root, setRoot] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (!root) return undefined;
    let trail: HTMLElement[] = []; // the focused control, then its ancestors up to the wrapper
    const remember = (e: Event) => {
      trail = [];
      // Only elements take focus.
      for (let el = e.target as HTMLElement | null; el && el !== root.parentElement; el = el.parentElement) trail.push(el);
    };
    const observer = new MutationObserver(() => {
      if (!trail.length || trail[0].isConnected) return;
      const survivor = trail.find((el) => el.isConnected) || root;
      trail = [];
      if (document.activeElement && document.activeElement !== document.body) return;
      let scope = survivor;
      while (scope !== root && !scope.querySelector('h1, h2, h3')) scope = scope.parentElement!;  // stops at the wrapper
      focusElement(scope.querySelector<HTMLElement>('h1, h2, h3') || scope);
    });
    root.addEventListener('focusin', remember);
    observer.observe(root, { childList: true, subtree: true });
    return () => {
      root.removeEventListener('focusin', remember);
      observer.disconnect();
    };
  }, [root]);
  return setRoot;
}
