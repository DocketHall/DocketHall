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

import { useCallback, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import { useLoad } from '../../core/useLoad.js';
import { ORDINANCE_PRESETS } from './constants.jsx';
import type { ComplaintSettingsOut } from '../../core/apiTypes/index.js';

/** Ordinance categories from Complaint Preferences (built-in list until they load). */
export function useOrdinancePresets() {
  const [presets, setPresets] = useState<string[]>(ORDINANCE_PRESETS);
  const load = useCallback(async () => {
    const s = await publicFetch<ComplaintSettingsOut>('/api/complaints/settings');
    if (Array.isArray(s?.ordinance_presets) && s.ordinance_presets.length) setPresets(s.ordinance_presets);
  }, []);
  return { presets, ...useLoad(load) };
}
