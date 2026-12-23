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

/** Documents an item asks for that are neither attached nor on file for the contractor. */
export function missingDocuments(use, categories, contractorInsured) {
  const have = categories.join(' ').toLowerCase();
  return [
    use?.requires_plans && !have.includes('plan') && 'Design Plans',
    use?.requires_coi && !have.includes('insurance') && !contractorInsured && 'Certificate of Insurance',
    use?.requires_survey && !have.includes('survey') && 'Land Survey / Photos',
  ].filter(Boolean);
}
