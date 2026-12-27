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

import type { SavedAddress } from '../types.js';
import type { AddressChecks } from './types.js';
import { cityMoment } from '../cityTime.js';

const RENEW_DAYS = 60;

/** Whether to offer to have an address verified: the city does so for this kind of address, and it is not done or under way. */
export function canAsk(address: SavedAddress, checks: AddressChecks | null | undefined, now = new Date()) {
  const { state, waiting, until }: Partial<NonNullable<SavedAddress['verification']>> = address.verification || {};
  if (!checks?.enabled || waiting || !checks.connections.includes(address.connection)) return false;
  if (state !== 'verified') return true;
  return cityMoment(`${until}T00:00`).getTime() - now.getTime() < RENEW_DAYS * 86400000;
}
