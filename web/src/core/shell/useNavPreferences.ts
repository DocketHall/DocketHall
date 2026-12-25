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

/** Which menu is showing, how much of it, and which groups are open: all remembered. */
export type NavView = 'staff' | 'member';
export type UiMode = 'simple' | 'full';

export function useNavPreferences() {
  const [navView, setNavView] = useState<NavView>(() => {
    try {
      const saved = localStorage.getItem('dockethall.navView');
      if (saved === 'staff' || saved === 'member') return saved;
    } catch { /* ignore storage errors */ }
    return 'staff';
  });
  const [uiMode, setUiMode] = useState<UiMode>(() => {
    try {
      const saved = localStorage.getItem('dockethall.uiMode');
      if (saved === 'simple' || saved === 'full') return saved;
    } catch { /* ignore storage errors */ }
    return 'simple';
  });
  const [openSubmenus, setOpenSubmenus] = useState<Record<string, boolean>>(() => {
    try {
      const saved = localStorage.getItem('dockethall.openSubmenus');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed && typeof parsed === 'object') return parsed;
      }
    } catch { /* ignore storage errors */ }
    return {};
  });

  useEffect(() => {
    try {
      localStorage.setItem('dockethall.openSubmenus', JSON.stringify(openSubmenus));
    } catch { /* ignore storage errors */ }
  }, [openSubmenus]);

  useEffect(() => {
    try {
      localStorage.setItem('dockethall.navView', navView);
    } catch { /* ignore storage errors */ }
  }, [navView]);

  useEffect(() => {
    try {
      localStorage.setItem('dockethall.uiMode', uiMode);
    } catch { /* ignore storage errors */ }
  }, [uiMode]);

  return { navView, setNavView, uiMode, setUiMode, openSubmenus, setOpenSubmenus };
}
