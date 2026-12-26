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

/** What this module adds to My Account. See core/myAccount/accountParts.js. */
export default {
  order: 20,
  tiles: ({ counts }: { counts: Record<string, number | undefined> }) => [
    { label: 'Open Code Complaints', value: counts.open_complaints, detail: `${counts.total_complaints ?? 0} total`, to: 'my-complaints' },
  ],
  links: ({ complaints = [] }: { complaints?: unknown[] }) => [{ label: `My Reports (${complaints.length}) →`, to: 'my-complaints' }],
  manages: 'code complaints',
};
