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

import { pointBounds } from './mapGeometry.js';
import type { MapParcel } from '../detailTypes.js';

/** `(lon, lat)` to the offline SVG's coordinates, fitted to every loaded ring and parcel. */
export interface GeoFeature {
  geometry?: { type: 'Polygon'; coordinates: number[][][] } | { type: 'MultiPolygon'; coordinates: number[][][][] };
  properties?: Record<string, string | number | undefined>;
}

export type GeoCache = Record<string, { lat: number; lon: number } | null>;
export type Projection = (lon: number, lat: number) => [number, number];
export type MapPin = MapParcel & { lat: number; lon: number; color: string };

export function buildProjection(geojsonFeatures: GeoFeature[], mapParcels: MapParcel[]) {
  const allPts: [number, number][] = [];
  for (const f of geojsonFeatures) {
    const rings = f.geometry?.type === 'Polygon' ? f.geometry.coordinates : (f.geometry?.type === 'MultiPolygon' ? f.geometry.coordinates.flat() : []);
    for (const ring of rings) {
      for (const pt of ring) {
        if (Array.isArray(pt) && pt.length >= 2) allPts.push([Number(pt[0]), Number(pt[1])]);
      }
    }
  }
  for (const mp of mapParcels) {
    if (mp.longitude != null && mp.latitude != null) allPts.push([Number(mp.longitude), Number(mp.latitude)]);
  }
  const [minX, maxX, minY, maxY] = pointBounds(allPts);
  const spanX = Math.max(0.0001, maxX - minX);
  const spanY = Math.max(0.0001, maxY - minY);
  const proj: Projection = (lon, lat) => [30 + ((lon - minX) / spanX) * 540, 270 - ((lat - minY) / spanY) * 240];
  return proj;
}

/** The mapped parcels that have a position, saved or looked up, with their pin colour. */
export function buildPins(mapParcels: MapParcel[], mapRegion: string, geoCache: GeoCache) {
  return mapParcels
    .map((mp): MapPin | null => {
      const q = (mp.latitude != null && mp.longitude != null)
        ? null
        : (/\b\d{5}\b/.test(mp.address || '') || /,\s*[A-Z]{2}\b/.test(mp.address || '') || !mapRegion.trim()
            ? (mp.address || '').trim()
            : `${(mp.address || '').trim()}, ${mapRegion.trim()}`);
      const c = (mp.latitude != null && mp.longitude != null)
        ? { lat: Number(mp.latitude), lon: Number(mp.longitude) }
        : (q ? geoCache[q] : null);
      if (!c) return null;
      return {
        ...mp,
        lat: c.lat,
        lon: c.lon,
        color: (mp.open_code_cases ?? 0) > 0 ? '#dc2626' : mp.open_code_cases === null ? '#4b5563' : (mp.active_permits > 0 ? '#2563eb' : '#15803d'),
      };
    })
    .filter((pin) => pin !== null);
}
