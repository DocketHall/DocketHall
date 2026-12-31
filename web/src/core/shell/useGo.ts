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

import { useCallback, useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router';

const TOP = { top: true };

/** Opens a page of the workspace by its address there, such as `permits-review/7`. The server writes some with a `#`. */
export function useGo(setMobileNavOpen: (open: boolean) => void) {
  const navigate = useNavigate();
  const { key, state } = useLocation();
  const toTop = Boolean((state as typeof TOP | null)?.top);

  useEffect(() => { if (toTop) window.scrollTo?.(0, 0); }, [key, toTop]);

  return useCallback((address: string | null | undefined) => {
    const clean = String(address || '').replace(/^\/app\/?/, '').replace(/^#/, '');
    const to = clean ? `/app/${clean}` : '/app';
    setMobileNavOpen(false);
    if (`${location.pathname}${location.search}` !== to) void navigate(to, { state: TOP });
  }, [navigate, setMobileNavOpen]);
}
