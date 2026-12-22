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

import { focusElement } from '../../core/useViewFocus.js';

/**
 * Call before an action that may remove or move the focused control (delete, accept,
 * reorder), then call the returned function when the action is done. If focus was lost
 * it goes to the control with the same `data-focus-key`, else the same action in the next
 * or previous row (`data-focus-group`), else the nearest heading (WCAG 2.4.3).
 */
export function holdFocus(control = document.activeElement) {
  const key = control?.getAttribute?.('data-focus-key');
  const group = control?.getAttribute?.('data-focus-group');
  const peers = group ? [...document.querySelectorAll(`[data-focus-group="${group}"]`)] : [];
  const at = peers.indexOf(control);
  const near = at >= 0 ? [peers[at + 1], peers[at - 1]] : [];
  const ancestors = [];
  for (let node = control?.parentElement; node; node = node.parentElement) ancestors.push(node);

  return () => setTimeout(() => {
    const active = document.activeElement;
    if (active && active !== document.body && active.isConnected) return;
    const keyed = key
      ? [...document.querySelectorAll('[data-focus-key]')].find((n) => n.getAttribute('data-focus-key') === key)
      : null;
    const target = [keyed, control, ...near].find((el) => el?.isConnected && el !== document.body);
    if (target && focusElement(target)) return;
    for (const node of ancestors) {
      const heading = node.isConnected && node.querySelector('h1, h2, h3');
      if (heading && focusElement(heading)) return;
    }
  }, 0);
}

/** The agenda to return focus to when the list reappears after "All Agendas" or Back. */
export const agendaReturn = { id: null };
