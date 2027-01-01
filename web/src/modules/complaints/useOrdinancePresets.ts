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

import { usePublicApi } from '../../core/usePublicApi.js';
import { ORDINANCE_PRESETS } from './constants.jsx';
import type { ComplaintSettingsOut } from '../../core/apiTypes/index.js';

/** Ordinance categories from Complaint Preferences (built-in list until they load). */
export function useOrdinancePresets() {
  // Once, like the preferences form, which reads the same address: neither may start from what the other had long ago.
  const { data, error, reload } = usePublicApi<ComplaintSettingsOut>('/api/complaints/settings', { once: true });
  return { presets: data?.ordinance_presets?.length ? data.ordinance_presets : ORDINANCE_PRESETS, loadError: error, reload };
}
