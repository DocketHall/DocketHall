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

import { announce } from '../../../core/announce.js';
import type { AppForm } from '../../../core/form.js';

export interface Position { latitude: string; longitude: string }

/** Put where the device is into the form, or say why that is not possible. */
export function pinLocation(form: Pick<AppForm<Position>, 'set' | 'setError'>) {
  if (!navigator.geolocation) {
    form.setError('Geolocation is not supported by your browser.');
    return;
  }
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      form.set('latitude', coords.latitude.toFixed(6));
      form.set('longitude', coords.longitude.toFixed(6));
      announce('Your location was added to the form.');
    },
    (err) => form.setError(err?.message || 'Unable to access your GPS location.'),
  );
}

/** A typed position as the API takes it. Check it with coordinateErrors first. */
export const positionOf = ({ latitude, longitude }: Position) => ({
  latitude: latitude.trim() === '' ? null : Number(latitude),
  longitude: longitude.trim() === '' ? null : Number(longitude),
});
