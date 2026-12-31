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

import type { ResidencyRequestOut, ResidencyRulesOut } from '../../core/apiTypes/index.js';

export type Connection = 'owner' | 'renter' | 'manager' | 'business' | 'other';

/** A verification request or verified address as staff see it (api/app/residency_routes.py, `_for_staff`). */
export type ResidencyRecord = ResidencyRequestOut;

export type ResidencyRequest = ResidencyRequestOut;

/** Who counts as a resident, and for how long. The years are text while being typed. */
export type ResidencyRules = ResidencyRulesOut;
