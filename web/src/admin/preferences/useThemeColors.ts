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

import { useWatch } from 'react-hook-form';
import { THEME_KEYS, themeOf } from './settings.js';
import type { PrefsForm, ThemeColors } from './types.js';

/** The colors in the form now, and how to change them. */
export function useThemeColors(form: PrefsForm) {
  const typed = useWatch({ control: form.control, name: THEME_KEYS });
  const colors = themeOf(Object.fromEntries(THEME_KEYS.map((key, index) => [key, typed[index]])));
  const setColors = (next: Partial<ThemeColors>) => {
    for (const key of THEME_KEYS) if (next[key] !== undefined) form.set(key, next[key]);
  };
  return [colors, setColors] as const;
}
