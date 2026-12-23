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

/** The menu drawer on phones. */
export function useMobileNav(headerRef) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [mobileNavTop, setMobileNavTop] = useState(0);
  const mobileMenuToggleRef = useRef(null);
  const navRef = useRef(null);

  useEffect(() => {
    if (!mobileNavOpen) return undefined;
    const onKeyDown = (e) => {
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
    navRef.current?.querySelector('[aria-current="page"], button')?.focus();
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
