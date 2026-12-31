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

import { useCallback, useEffect, useState } from 'react';
import { notNeeded } from '../../../core/notNeeded.js';
import { useAssistantChanges } from '../../../core/assistantChanges.js';
import { api } from '../../../core/api.js';
import type { MapParcel, Parcel } from '../detailTypes.js';
import type { BrandingOut, MapParcelOut, ParcelOut } from '../../../core/apiTypes/index.js';

/** The saved and mapped parcels, and the region used to look up addresses without coordinates. */
export function useParcelDirectory() {
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [mapParcels, setMapParcels] = useState<MapParcel[]>([]);
  const [parcelsError, setParcelsError] = useState('');
  const [mapError, setMapError] = useState('');
  const [mapRegion, setMapRegion] = useState(() => {
    try { return localStorage.getItem('dockethall.mapRegion') || ''; } catch { return ''; }
  });

  const loadParcels = useCallback(() => {
    api<ParcelOut[]>('/api/permits/parcels')
      .then((rows) => {
        setParcels(Array.isArray(rows) ? rows : []);
        setParcelsError('');
      })
      .catch((err) => setParcelsError(err.message || 'Saved parcels could not be loaded.'));
    api<MapParcelOut[]>('/api/permits/parcels/map')
      .then((rows) => {
        setMapParcels(Array.isArray(rows) ? rows : []);
        setMapError('');
      })
      .catch((err) => setMapError(err.message || 'Request failed.'));
  }, []);

  useEffect(() => {
    loadParcels();
    api<BrandingOut>('/api/branding')
      .then((b) => {
        setMapRegion((prev) => {
          if (prev) return prev;
          const t = (b?.city_title || '').trim();
          return t;
        });
      })
      .catch(notNeeded('it only suggests a region for address lookups, which can be typed'));
  }, [loadParcels]);

  useAssistantChanges(loadParcels);

  useEffect(() => {
    try {
      if (mapRegion) localStorage.setItem('dockethall.mapRegion', mapRegion);
    } catch { /* ignore */ }
  }, [mapRegion]);

  return { parcels, mapParcels, parcelsError, mapError, loadParcels, mapRegion, setMapRegion };
}
