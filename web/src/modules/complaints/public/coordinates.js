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

/**
 * What is wrong with a typed map position, as field errors FormError can show.
 * Both boxes may be empty; one alone, or anything that is not a number in range, is an error.
 * Without this check a mistyped value was sent as "no location" and silently dropped.
 * @param {string} lat
 * @param {string} lng
 * @returns {{ loc: string[], msg: string }[]}
 */
export function coordinateErrors(lat, lng) {
  const errors = [];
  const check = (raw, field, name, limit, example) => {
    const text = String(raw ?? '').trim();
    if (!text) return false;
    const n = Number(text);
    if (!Number.isFinite(n) || Math.abs(n) > limit) {
      errors.push({ loc: ['body', field], msg: `${name} must be a number between -${limit} and ${limit}, such as ${example}.` });
    }
    return true;
  };
  const hasLat = check(lat, 'latitude', 'Latitude', 90, '45.068000');
  const hasLng = check(lng, 'longitude', 'Longitude', 180, '-92.971000');
  if (hasLat !== hasLng && !errors.length) {
    errors.push(hasLat
      ? { loc: ['body', 'longitude'], msg: 'Enter the longitude too, or clear the latitude.' }
      : { loc: ['body', 'latitude'], msg: 'Enter the latitude too, or clear the longitude.' });
  }
  return errors;
}
