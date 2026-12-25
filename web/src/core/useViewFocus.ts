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

import { useEffect, useRef, useState } from 'react';
import type { RefObject } from 'react';

// Enough to find the same control again after its list was unmounted and re-rendered.
function describe(el: HTMLElement | null) {
  if (!el || el === document.body) return null;
  return {
    el,
    id: el.id,
    focusKey: el.getAttribute('data-focus-key'),
    tag: el.tagName,
    label: el.getAttribute('aria-label'),
    text: (el.textContent || '').trim(),
  };
}

function find(d: ReturnType<typeof describe>) {
  if (!d) return null;
  if (d.el.isConnected) return d.el;
  if (d.focusKey) {
    const hit = [...document.querySelectorAll<HTMLElement>('[data-focus-key]')].find((n) => n.getAttribute('data-focus-key') === d.focusKey);
    if (hit) return hit;
  }
  if (d.id && document.getElementById(d.id)) return document.getElementById(d.id);
  // Elements of this page are HTML or SVG, and both can be focused.
  const matches = ([...document.getElementsByTagName(d.tag)] as HTMLElement[]).filter(
    (n) => n.getAttribute('aria-label') === d.label && (n.textContent || '').trim() === d.text,
  );
  // Ambiguous text such as several "Edit" buttons: better the heading than the wrong row.
  return matches.length === 1 ? matches[0] : null;
}

/** Focus any element, making headings and containers programmatically focusable. */
export function focusElement(el: HTMLElement | null | undefined) {
  if (!el) return false;
  if (!el.matches('a[href], button, input, select, textarea, [tabindex]')) el.setAttribute('tabindex', '-1');
  el.focus();
  return document.activeElement === el;
}

function fallbackHeading() {
  return document.querySelector<HTMLElement>('main h1, main h2, h1, h2') || document.querySelector('main');
}

/**
 * Move focus when a view opens or closes inside a page (WCAG 2.4.3).
 *
 *   const headingRef = useViewFocus(openId, { ready: Boolean(record) });
 *   <h2 ref={headingRef}>…</h2>
 *
 * Opening (or switching) focuses the ref'd heading once `ready`. Closing returns focus
 * to the control that opened the view, else to `fallbackRef`, else the page heading.
 * Call it in a component that stays mounted while the view opens and closes.
 *
 * @param viewKey Record id or edit mode; null/false/'' when the list is showing.
 * @param opts `focusOnMount` also focuses a view that is already open on first render.
 */
export function useViewFocus<E extends HTMLElement = HTMLHeadingElement>(
  viewKey: unknown,
  { ready = true, fallbackRef, focusOnMount = false }:
    { ready?: boolean; fallbackRef?: RefObject<HTMLElement | null>; focusOnMount?: boolean } = {},
) {
  const headingRef = useRef<E>(null);
  const key = viewKey === null || viewKey === undefined || viewKey === false ? '' : String(viewKey);
  const [view, setView] = useState<{ key: string; opener: ReturnType<typeof describe>; seq: number }>(
    () => ({ key: focusOnMount ? '' : key, opener: null, seq: 0 }),
  );
  const handled = useRef(0);

  // Captured during render: by the time effects run the opener may already be gone.
  if (key !== view.key) {
    const opener = key && !view.key && typeof document !== 'undefined' ? describe(document.activeElement as HTMLElement | null) : view.opener;
    setView({ key, opener, seq: view.seq + 1 });
  }

  useEffect(() => {
    if (handled.current === view.seq || !ready) return;
    if (view.key) {
      if (!headingRef.current) return;
      handled.current = view.seq;
      focusElement(headingRef.current);
    } else {
      handled.current = view.seq;
      focusElement(find(view.opener) || fallbackRef?.current || fallbackHeading());
    }
  });

  return headingRef;
}
