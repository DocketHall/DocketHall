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
import { ORDINANCE_PRESETS } from './constants.jsx';

/** Ordinance categories from Complaint Preferences (built-in list until they load). */
export function useOrdinancePresets() {
  const [presets, setPresets] = useState<string[]>(ORDINANCE_PRESETS);
  useEffect(() => {
    let active = true;
    fetch('/api/complaints/settings', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((s) => {
        if (active && Array.isArray(s?.ordinance_presets) && s.ordinance_presets.length) setPresets(s.ordinance_presets);
      })
      .catch(() => { /* suggestions only; the built-in list stays */ });
    return () => { active = false; };
  }, []);
  return presets;
}
