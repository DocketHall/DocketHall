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
import { FOCUSABLE_SELECTOR } from '../a11y.js';

/** The menu drawer on phones. */
export function useMobileNav(headerRef: RefObject<HTMLElement | null>) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [mobileNavTop, setMobileNavTop] = useState(0);
  const mobileMenuToggleRef = useRef<HTMLButtonElement>(null);
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!mobileNavOpen) return undefined;
    const onKeyDown = (e: KeyboardEvent) => {
      // A question asked over the drawer, such as about unsaved changes, has its own keys.
      if (document.activeElement?.closest('[role="dialog"]')) return;
      if (e.key === 'Tab') {
        // The menu button, which closes the drawer, is outside it, in the header.
        const stops = [mobileMenuToggleRef.current, ...(navRef.current?.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR) || [])].filter(Boolean);
        const at = stops.indexOf(document.activeElement as HTMLElement | null);  // only looked up in the list
        const next = e.shiftKey ? (at <= 0 ? stops.length : at) - 1 : (at + 1) % stops.length;
        e.preventDefault();
        stops[next]?.focus();
        return;
      }
      if (e.key === 'Escape') {
        setMobileNavOpen(false);
        mobileMenuToggleRef.current?.focus();
      }
    };
    // Leaving the phone layout (rotation, resize) must not leave the page locked.
    const onResize = () => { if (window.innerWidth > 820) setMobileNavOpen(false); };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('resize', onResize);
    document.body.classList.add('nav-drawer-open');
    navRef.current?.querySelector<HTMLElement>('[aria-current="page"], button, a[href]')?.focus();
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('resize', onResize);
      document.body.classList.remove('nav-drawer-open');
    };
  }, [mobileNavOpen]);

  const toggleMobileNav = () => {
    // Under the header wherever the page is scrolled to.
    setMobileNavTop(Math.max(0, Math.round(headerRef.current?.getBoundingClientRect().bottom || 0)));
    setMobileNavOpen((v) => !v);
  };

  return { mobileNavOpen, setMobileNavOpen, mobileNavTop, mobileMenuToggleRef, navRef, toggleMobileNav };
}
