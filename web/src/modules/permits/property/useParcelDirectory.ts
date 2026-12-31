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
import { listOf, together } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { BrandingOut, MapParcelOut, ParcelOut } from '../../../core/apiTypes/index.js';

/** The saved and mapped parcels, and the region used to look up addresses without coordinates. */
export function useParcelDirectory() {
  const saved = useApi<ParcelOut[]>('/api/permits/parcels', { fallback: 'Saved parcels could not be loaded.' });
  const mapped = useApi<MapParcelOut[]>('/api/permits/parcels/map', { fallback: 'Request failed.' });
  // It only suggests a region, which can be typed, so a failure is not told.
  const { data: branding } = useApi<BrandingOut>('/api/branding');
  const [typedRegion, setMapRegion] = useState(() => {
    try { return localStorage.getItem('dockethall.mapRegion') || null; } catch { return null; }
  });
  const mapRegion = typedRegion ?? (branding?.city_title || '').trim();

  useEffect(() => {
    try {
      if (mapRegion) localStorage.setItem('dockethall.mapRegion', mapRegion);
    } catch { /* ignore */ }
  }, [mapRegion]);

  return {
    parcels: listOf(saved.data), mapParcels: listOf(mapped.data), parcelsError: saved.error, mapError: mapped.error,
    retryParcels: together(saved, mapped).reload, mapRegion, setMapRegion,
  };
}
