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
 * The addresses people keep under My Account to fill in forms. Nobody has checked them unless `verification` says so.
 * `is_resident` is whether the city counts the person as a resident there today; the server decides, and checks again.
 * @typedef {{ state: 'none' | 'verified' | 'declined' | 'expired' | 'ended', waiting: boolean, until: string,
 *   reason: string, is_resident: boolean }} Verification
 * @typedef {{ id: number, label: string, line1: string, line2: string, city: string, state: string,
 *   zip_code: string, connection: string, is_mailing: boolean, verification?: Verification }} SavedAddress
 */

export const CONNECTIONS = [
  ['owner', 'I own it'],
  ['renter', 'I rent it'],
  ['manager', 'Landlord or manager'],
  ['business', 'My business is there'],
  ['other', 'Other'],
];

export const PROOF_KINDS = [
  ['utility_bill', 'Utility bill'],
  ['lease', 'Lease'],
  ['tax_statement', 'Property tax statement'],
  ['photo_id', 'Driver’s license or state ID'],
  ['other', 'Something else'],
];

/** Whether the city counts this person as a resident, as far as this page knows. */
export function isResident(me) {
  return (me?.addresses || []).some((a) => a.verification?.is_resident);
}

/** As one line, the way forms send an address: "12 Oak St, Unit 2, Oakridge, MN 55000". */
export function addressText(address) {
  const { line1, line2, city, state, zip_code: zip } = address;
  return [line1, line2, city, [state, zip].filter(Boolean).join(' ')].filter(Boolean).join(', ');
}

/** The mailing address on the account as one line, or ''. */
export function mailingAddressText(me) {
  const mailing = (me?.addresses || []).find((a) => a.is_mailing);
  return mailing ? addressText(mailing) : '';
}
