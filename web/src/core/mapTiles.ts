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

/** Where places fall on the square tiles of a web map, and back. */
export const TILE_SIZE = 256;

export function lonToWorldX(lon: number, zoom: number) {
  return ((lon + 180) / 360) * (2 ** zoom) * TILE_SIZE;
}

export function latToWorldY(lat: number, zoom: number) {
  const clamped = Math.max(-85.0511, Math.min(85.0511, lat));
  const rad = (clamped * Math.PI) / 180;
  return ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * (2 ** zoom) * TILE_SIZE;
}

export function worldXToLon(x: number, zoom: number) {
  return (x / ((2 ** zoom) * TILE_SIZE)) * 360 - 180;
}

export function worldYToLat(y: number, zoom: number) {
  const n = Math.PI * (1 - (2 * y) / ((2 ** zoom) * TILE_SIZE));
  return (Math.atan(Math.sinh(n)) * 180) / Math.PI;
}

/** The OpenStreetMap tiles that fill a window of this size around a point, and where each goes in it. */
export function tilesAround(lat: number, lon: number, zoom: number, width: number, height: number) {
  const left = lonToWorldX(lon, zoom) - width / 2;
  const top = latToWorldY(lat, zoom) - height / 2;
  const max = 2 ** zoom;
  const tiles: { key: string; left: number; top: number; src: string }[] = [];
  for (let tx = Math.floor(left / TILE_SIZE); tx <= Math.floor((left + width) / TILE_SIZE); tx += 1) {
    const wrapped = ((tx % max) + max) % max;
    const lastRow = Math.min(max - 1, Math.floor((top + height) / TILE_SIZE));
    for (let ty = Math.max(0, Math.floor(top / TILE_SIZE)); ty <= lastRow; ty += 1) {
      tiles.push({
        key: `${zoom}-${tx}-${ty}`,
        left: tx * TILE_SIZE - left,
        top: ty * TILE_SIZE - top,
        src: `https://tile.openstreetmap.org/${zoom}/${wrapped}/${ty}.png`,
      });
    }
  }
  return tiles;
}
