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
import type { MapParcel } from '../detailTypes.js';
import type { GeoCache, GeoFeature } from './mapData.js';

const GEOCODE_DELAY_MS = 800;

/** Map view state, the parcel in focus, and the outside address lookup for it. */
export type ParcelMap = ReturnType<typeof useParcelMap>;

export function useParcelMap({ mapParcels, mapRegion, parcelId, address }: {
  mapParcels: MapParcel[]; mapRegion: string; parcelId?: string; address?: string;
}) {
  const [showMap, setShowMap] = useState(false);
  const [mapView, setMapView] = useState('map');
  const [mapZoom, setMapZoom] = useState(15);
  const [selectedMapParcelId, setSelectedMapParcelId] = useState<number | null>(null);
  const [geoCache, setGeoCache] = useState<GeoCache>({});
  const [geojsonFeatures, setGeojsonFeatures] = useState<GeoFeature[]>([]);

  const activeMapParcel = mapParcels.find((m) => m.id === selectedMapParcelId)
    || mapParcels.find((m) => (parcelId && m.parcel_id === parcelId) || (address && m.address === address))
    || mapParcels[0]
    || null;

  const activeMapQuery = (() => {
    if (activeMapParcel && activeMapParcel.latitude != null && activeMapParcel.longitude != null) {
      return `${activeMapParcel.latitude},${activeMapParcel.longitude}`;
    }
    const rawAddr = (activeMapParcel?.address || address || '').trim();
    const reg = mapRegion.trim();
    if (!rawAddr) return reg;
    if (/\b\d{5}\b/.test(rawAddr) || /,\s*[A-Z]{2}\b/.test(rawAddr) || !reg) {
      return rawAddr;
    }
    return `${rawAddr}, ${reg}`;
  })();

  useEffect(() => {
    if (!showMap || mapView !== 'map') return undefined;
    if (activeMapParcel && activeMapParcel.latitude != null && activeMapParcel.longitude != null) {
      return undefined;
    }
    if (!activeMapQuery || geoCache[activeMapQuery] !== undefined) return undefined;
    const ctrl = new AbortController();
    // Wait until typing stops: every lookup goes to an outside service.
    const timer = setTimeout(() => {
      fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(activeMapQuery)}`, {
        signal: ctrl.signal,
      })
        .then((r) => (r.ok ? r.json() : []))
        .then((rows) => {
          const first = Array.isArray(rows) && rows[0];
          setGeoCache((prev) => ({
            ...prev,
            [activeMapQuery]: first ? { lat: Number(first.lat), lon: Number(first.lon) } : null,
          }));
        })
        .catch(() => {});
    }, GEOCODE_DELAY_MS);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [showMap, mapView, activeMapParcel, activeMapQuery, geoCache]);

  return {
    showMap, setShowMap, mapView, setMapView, mapZoom, setMapZoom, setSelectedMapParcelId,
    geoCache, geojsonFeatures, setGeojsonFeatures, activeMapParcel, activeMapQuery,
  };
}
