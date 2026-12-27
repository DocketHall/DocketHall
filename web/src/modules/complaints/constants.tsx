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

export const ORDINANCE_PRESETS = [
  'Zoning / Land Use',
  'Property Maintenance / Nuisance',
  'Noise / Animal Control',
  'Sign / Right-of-Way',
  'Other / Unknown',
];

export const ASSISTING_AGENCIES = [
  'City Staff',
  'Law Enforcement',
  'Planning & Zoning',
  'Planning Commission',
  'City Council',
];

/** Whether nothing more is to be done on a case. */
export const isClosedStatus = (status?: string) => status === 'resolved' || status === 'dismissed';
