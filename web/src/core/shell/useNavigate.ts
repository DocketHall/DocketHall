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

import { useCallback } from 'react';
import { pushUrl } from '../router.js';
import { guardNavigation, rememberUrl } from '../unsavedChanges.js';

/** Moves within the workspace, after asking about unsaved changes. */
export function useNavigate(setHash: (hash: string) => void, setMobileNavOpen: (open: boolean) => void) {
  const navigate = useCallback((targetHash: string | null | undefined) => {
    const clean = String(targetHash || '').replace(/^\/app\/?/, '').replace(/^#/, '');
    const nextUrl = clean ? `/app/${clean}` : '/app';
    const curUrl = `${location.pathname}${location.search}`;
    const go = () => {
      if (curUrl !== nextUrl) {
        pushUrl(nextUrl);
        window.scrollTo?.(0, 0);
      }
      rememberUrl();
      setHash(clean);
      setMobileNavOpen(false);
    };
    if (curUrl === nextUrl) go();
    else guardNavigation(go, { to: nextUrl });
  }, [setHash, setMobileNavOpen]);

  return navigate;
}
