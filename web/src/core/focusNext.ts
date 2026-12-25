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

import { focusElement } from './useViewFocus.js';

/**
 * For a control that removes its own row: remember where focus was, then, once React has
 * re-rendered, focus the same action on the next row, else the fallback.
 *
 *   const restore = focusNextAfterRemoval(event.currentTarget, '[data-resolve]', () => headingEl);
 *   await remove(); restore();
 */
export function focusNextAfterRemoval(
  button: Element | null | undefined, selector: string, fallback?: () => HTMLElement | null | undefined,
) {
  if (!button) return () => {};
  const root = button.ownerDocument;
  const index = [...root.querySelectorAll(selector)].indexOf(button);
  return () => setTimeout(() => {
    if (button.isConnected) return;
    // Do not pull focus back if the user has already moved somewhere else.
    if (root.activeElement && root.activeElement !== root.body) return;
    const left = root.querySelectorAll<HTMLElement>(selector);
    focusElement(left[Math.min(index, left.length - 1)] || fallback?.());
  }, 0);
}
