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

import type { MapParcel } from '../detailTypes.js';

export const TILE_SIZE = 256;

/** `[minX, maxX, minY, maxY]` in one pass; spreading a large layer into Math.min overflows the stack. */
export function pointBounds(points: [number, number][]) {
  const b = [Infinity, -Infinity, Infinity, -Infinity];
  for (const [x, y] of points) {
    if (x < b[0]) b[0] = x;
    if (x > b[1]) b[1] = x;
    if (y < b[2]) b[2] = y;
    if (y > b[3]) b[3] = y;
  }
  return points.length ? b : [0, 1, 0, 1];
}

export function lonToWorldX(lon: number, zoom: number) {
  return ((lon + 180) / 360) * (2 ** zoom) * TILE_SIZE;
}

export function latToWorldY(lat: number, zoom: number) {
  const clamped = Math.max(-85.0511, Math.min(85.0511, lat));
  const rad = (clamped * Math.PI) / 180;
  return ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * (2 ** zoom) * TILE_SIZE;
}

/** Status as a glyph and words, so map pins do not rely on colour alone (WCAG 1.4.1). */
export function parcelStatus(p: Pick<MapParcel, 'open_code_cases' | 'active_permits'>) {
  if ((p.open_code_cases ?? 0) > 0) return { glyph: '!', label: 'open code case' };
  if (p.open_code_cases === null) return { glyph: '?', label: 'code cases unavailable' };
  if (p.active_permits > 0) return { glyph: 'P', label: 'active permit' };
  return { glyph: '✓', label: 'clear' };
}
