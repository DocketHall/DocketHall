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

import { useLayoutEffect } from 'react';
import type { RefObject } from 'react';
import { focusElement } from './useViewFocus.js';

// Raised to call off the looks still waiting.
let generation = 0;

// Set while the controls of one removed row, such as a button and the menu around it, ask together.
let askedNow = false;

/** Call off the looks for a row removed before this one: they no longer know which rows are left. */
function startLooking() {
  if (!askedNow) {
    generation += 1;
    askedNow = true;
    queueMicrotask(() => { askedNow = false; });
  }
  return generation;
}

/** Forget the looks still waiting, so that one test's cannot move the focus in the next. */
export function dropHeldFocus() {
  generation += 1;
}

/**
 * Call before an action that may remove or move the focused control (delete, accept,
 * reorder), then call the returned function when the action is done. If focus was lost
 * it goes to the control with the same `data-focus-key`, else the same action in the next
 * or previous row (`data-focus-group`, or `sameActions` when given), else the nearest
 * heading (WCAG 2.4.3).
 */
export function holdFocus(
  control: Element | null = document.activeElement,
  sameActions: (Element | null | undefined)[] = [],
) {
  const key = control?.getAttribute?.('data-focus-key');
  const group = control?.getAttribute?.('data-focus-group');
  const peers = group && !sameActions.length ? [...document.querySelectorAll(`[data-focus-group="${group}"]`)] : sameActions;
  const at = peers.indexOf(control);
  const near = at >= 0 ? [peers[at + 1], peers[at - 1]] : [];
  const ancestors: HTMLElement[] = [];
  for (let node = control?.parentElement; node; node = node.parentElement) ancestors.push(node);

  let asked = generation;
  const restore = () => {
    if (asked !== generation) return;
    const active = document.activeElement;
    if (active && active !== document.body && active.isConnected) return;
    const keyed = key
      ? [...document.querySelectorAll('[data-focus-key]')].find((n) => n.getAttribute('data-focus-key') === key)
      : null;
    const target = [keyed, control, ...near].find((el) => el?.isConnected && el !== document.body);
    // Elements of this page are HTML or SVG, and both can be focused.
    if (target && focusElement(target as HTMLElement)) return;
    for (const node of ancestors) {
      const heading = node.isConnected && node.querySelector<HTMLElement>('h1, h2, h3');
      if (heading && focusElement(heading)) return;
    }
  };

  // Twice: in Safari the first look can come before the list is redrawn, and moving a row drops its focus.
  return () => {
    asked = startLooking();
    return setTimeout(() => {
      restore();
      requestAnimationFrame(() => setTimeout(restore, 0));
    }, 0);
  };
}

const CONTROLS = 'button, a[href]';

/**
 * For the actions of a list row: when the row is removed while one of them has focus, such
 * as after a delete, focus the same action in the next or previous row, else the heading.
 * @param ref the element around the row's actions
 * @param selector finds that element in every row
 */
export function useRowFocus(ref: RefObject<HTMLElement | null>, selector: string) {
  // A layout effect ends while the row is still in the page, so its neighbours can be found.
  useLayoutEffect(() => {
    const root = ref.current;
    return () => {
      const control = document.activeElement;
      if (!root?.contains(control)) return;
      const at = [...root.querySelectorAll(CONTROLS)].indexOf(control as HTMLElement); // contains() was true
      const rows = root.closest('table, ul, ol, [role="list"]')?.querySelectorAll(selector) || [root];
      const sameActions = [...rows].map((row) => {
        if (row === root) return control;
        const controls = row.querySelectorAll(CONTROLS);
        return controls[Math.min(at, controls.length - 1)];
      });
      holdFocus(control, sameActions)();
    };
  }, [ref, selector]);
}
